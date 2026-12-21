import uuid
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import enforce_branch_scope, get_current_user, require_roles
from app.models.admin import User
from app.models.audit import FuelAuditLog
from app.models.driver import (
    Driver,
    DriverCard,
    DriverCardTransaction,
    DriverEquipmentBinding,
    DriverPayrollMonthly,
    DriverTimesheetDay,
)
from app.models.enums import DriverShiftRosterEnum, SystemRoleEnum, TimesheetDayCodeEnum
from app.models.fleet import Equipment
from app.models.forms import ShiftReport
from app.schemas.drivers import (
    DriverProfileCreate,
    DriverProfileResponse,
    DriverProfileUpdate,
    DriverReplacementRecord,
    DriverReplacementRequest,
    DriverTimesheetUpdateRequest,
)
from app.schemas.maintenance_subrent import (
    DriverPayrollMonthlyResponse,
    PayrollRecalculateRequest,
)
from app.services.serializers import build_driver_profiles

router = APIRouter(prefix="/drivers", tags=["Drivers, Timesheet T-13 & Replacements"])


@router.get("", response_model=List[DriverProfileResponse])
async def list_drivers(
    branch_id: str = Query(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[DriverProfileResponse]:
    scoped = enforce_branch_scope(current_user, branch_id)
    profiles, _ = await build_driver_profiles(db, scoped)
    return profiles


@router.post("", response_model=DriverProfileResponse, status_code=status.HTTP_201_CREATED)
async def create_driver(
    payload: DriverProfileCreate,
    current_user: User = Depends(
        require_roles(SystemRoleEnum.admin, SystemRoleEnum.top_manager, SystemRoleEnum.fleet_manager)
    ),
    db: AsyncSession = Depends(get_db),
) -> DriverProfileResponse:
    enforce_branch_scope(current_user, payload.branch_id)
    if payload.assigned_equipment_ids:
        eqs = (
            await db.execute(select(Equipment).where(Equipment.id.in_(payload.assigned_equipment_ids)))
        ).scalars().all()
        for eq in eqs:
            if eq.branch_id != payload.branch_id:
                raise HTTPException(
                    status_code=422,
                    detail="Нельзя закрепить технику другого участка за водителем",
                )

    driver_id = f"drv-{uuid.uuid4().hex[:8]}"
    drv = Driver(
        id=driver_id,
        branch_id=payload.branch_id,
        name=payload.name,
        phone=payload.phone,
        max_linked=payload.max_linked,
        shift_roster=DriverShiftRosterEnum(payload.shift_roster.value),
        needs_replacement=payload.needs_replacement,
        replacement_reason=payload.replacement_reason,
    )
    db.add(drv)
    await db.flush()

    if payload.card_last4:
        db.add(
            DriverCard(
                branch_id=payload.branch_id,
                driver_id=driver_id,
                card_last4=payload.card_last4,
                monthly_limit_rub=payload.card_limit_rub or 150000.0,
                is_active=True,
            )
        )

    for eq_id in payload.assigned_equipment_ids:
        db.add(
            DriverEquipmentBinding(
                branch_id=payload.branch_id,
                driver_id=driver_id,
                equipment_id=eq_id,
                is_temporary_replacement=False,
                set_by_role="fleet_manager",
            )
        )

    for iso_day, code in payload.timesheet_days.items():
        d_val = date.fromisoformat(iso_day)
        hours = 10.0 if code.value in ("Я", "Н") else 0.0
        db.add(
            DriverTimesheetDay(
                branch_id=payload.branch_id,
                driver_id=driver_id,
                doc_date=d_val,
                day_code=TimesheetDayCodeEnum(code.value),
                worked_hours=hours,
            )
        )

    await db.commit()
    profiles, _ = await build_driver_profiles(db, payload.branch_id)
    return next(p for p in profiles if p.id == driver_id)


@router.patch("/{driver_id}", response_model=DriverProfileResponse)
async def update_driver(
    driver_id: str,
    payload: DriverProfileUpdate,
    current_user: User = Depends(
        require_roles(SystemRoleEnum.admin, SystemRoleEnum.top_manager, SystemRoleEnum.fleet_manager)
    ),
    db: AsyncSession = Depends(get_db),
) -> DriverProfileResponse:
    drv = (await db.execute(select(Driver).where(Driver.id == driver_id))).scalar_one_or_none()
    if not drv:
        raise HTTPException(status_code=404, detail="Водитель не найден")
    enforce_branch_scope(current_user, drv.branch_id)

    if payload.name is not None:
        drv.name = payload.name
    if payload.phone is not None:
        drv.phone = payload.phone
    if payload.max_linked is not None:
        drv.max_linked = payload.max_linked
    if payload.shift_roster is not None:
        drv.shift_roster = DriverShiftRosterEnum(payload.shift_roster.value)
    if payload.needs_replacement is not None:
        drv.needs_replacement = payload.needs_replacement
    if payload.replacement_reason is not None:
        drv.replacement_reason = payload.replacement_reason

    if payload.card_last4 is not None or payload.card_limit_rub is not None:
        card = (
            await db.execute(
                select(DriverCard).where(DriverCard.driver_id == driver_id, DriverCard.is_active.is_(True))
            )
        ).scalar_one_or_none()
        if card:
            if payload.card_last4 is not None:
                card.card_last4 = payload.card_last4
            if payload.card_limit_rub is not None:
                card.monthly_limit_rub = payload.card_limit_rub
        elif payload.card_last4:
            db.add(
                DriverCard(
                    branch_id=drv.branch_id,
                    driver_id=driver_id,
                    card_last4=payload.card_last4,
                    monthly_limit_rub=payload.card_limit_rub or 150000.0,
                    is_active=True,
                )
            )

    if payload.assigned_equipment_ids is not None:
        if payload.assigned_equipment_ids:
            eqs = (
                await db.execute(select(Equipment).where(Equipment.id.in_(payload.assigned_equipment_ids)))
            ).scalars().all()
            if len(eqs) != len(set(payload.assigned_equipment_ids)) or any(e.branch_id != drv.branch_id for e in eqs):
                raise HTTPException(
                    status_code=422,
                    detail="Вся закрепляемая техника должна принадлежать тому же участку, что и водитель",
                )
        await db.execute(
            delete(DriverEquipmentBinding).where(
                DriverEquipmentBinding.driver_id == driver_id,
                DriverEquipmentBinding.is_temporary_replacement.is_(False),
            )
        )
        for eq_id in payload.assigned_equipment_ids:
            db.add(
                DriverEquipmentBinding(
                    branch_id=drv.branch_id,
                    driver_id=driver_id,
                    equipment_id=eq_id,
                    is_temporary_replacement=False,
                    set_by_role="fleet_manager",
                )
            )

    if payload.timesheet_days is not None:
        for iso_day, code in payload.timesheet_days.items():
            d_val = date.fromisoformat(iso_day)
            hours = 10.0 if code.value in ("Я", "Н") else 0.0
            day_row = (
                await db.execute(
                    select(DriverTimesheetDay).where(
                        DriverTimesheetDay.driver_id == driver_id,
                        DriverTimesheetDay.doc_date == d_val,
                    )
                )
            ).scalar_one_or_none()
            if day_row:
                day_row.day_code = TimesheetDayCodeEnum(code.value)
                day_row.worked_hours = hours
            else:
                db.add(
                    DriverTimesheetDay(
                        branch_id=drv.branch_id,
                        driver_id=driver_id,
                        doc_date=d_val,
                        day_code=TimesheetDayCodeEnum(code.value),
                        worked_hours=hours,
                    )
                )
            if code.value == "Б" and payload.needs_replacement is None:
                drv.needs_replacement = True

    await db.commit()
    profiles, _ = await build_driver_profiles(db, drv.branch_id)
    return next(p for p in profiles if p.id == driver_id)


@router.put("/replacements/{equipment_id}", response_model=DriverReplacementRecord)
async def set_equipment_replacement(
    equipment_id: str,
    payload: DriverReplacementRequest,
    current_user: User = Depends(
        require_roles(SystemRoleEnum.admin, SystemRoleEnum.top_manager, SystemRoleEnum.fleet_manager)
    ),
    db: AsyncSession = Depends(get_db),
) -> DriverReplacementRecord:
    eq = await db.scalar(select(Equipment).where(Equipment.id == equipment_id).with_for_update())
    if not eq:
        raise HTTPException(status_code=404, detail="Единица техники не найдена")
    enforce_branch_scope(current_user, eq.branch_id)

    drv = (await db.execute(select(Driver).where(Driver.id == payload.driver_id))).scalar_one_or_none()
    if not drv or drv.branch_id != eq.branch_id:
        raise HTTPException(
            status_code=422,
            detail="Заменяющий водитель должен принадлежать тому же участку, что и техника",
        )

    await db.execute(
        delete(DriverEquipmentBinding).where(
            DriverEquipmentBinding.equipment_id == equipment_id,
            DriverEquipmentBinding.is_temporary_replacement.is_(True),
        )
    )
    role = "fleet_manager" if current_user.role == SystemRoleEnum.fleet_manager else "director_admin"
    binding = DriverEquipmentBinding(
        branch_id=eq.branch_id,
        driver_id=drv.id,
        equipment_id=equipment_id,
        is_temporary_replacement=True,
        set_by_role=role,
        reason=payload.reason,
    )
    db.add(binding)
    await db.commit()
    await db.refresh(binding)
    return DriverReplacementRecord(
        equipment_id=equipment_id,
        driver_id=drv.id,
        driver_name=drv.name,
        driver_phone=drv.phone,
        set_by_role=role,
        reason=binding.reason,
        updated_at=binding.updated_at,
    )


@router.put("/{driver_id}/timesheet", response_model=DriverProfileResponse)
async def update_driver_timesheet(
    driver_id: str,
    payload: DriverTimesheetUpdateRequest,
    current_user: User = Depends(
        require_roles(SystemRoleEnum.admin, SystemRoleEnum.top_manager, SystemRoleEnum.fleet_manager)
    ),
    db: AsyncSession = Depends(get_db),
) -> DriverProfileResponse:
    drv = (await db.execute(select(Driver).where(Driver.id == driver_id))).scalar_one_or_none()
    if not drv:
        raise HTTPException(status_code=404, detail="Водитель не найден")
    enforce_branch_scope(current_user, drv.branch_id)

    has_sick = False
    for iso_day, code in payload.days.items():
        d_val = date.fromisoformat(iso_day)
        hours = 10.0 if code.value in ("Я", "Н") else 0.0
        if code.value == "Б":
            has_sick = True
        row = (
            await db.execute(
                select(DriverTimesheetDay).where(
                    DriverTimesheetDay.driver_id == driver_id,
                    DriverTimesheetDay.doc_date == d_val,
                )
            )
        ).scalar_one_or_none()
        if row:
            row.day_code = TimesheetDayCodeEnum(code.value)
            row.worked_hours = hours
        else:
            db.add(
                DriverTimesheetDay(
                    branch_id=drv.branch_id,
                    driver_id=driver_id,
                    doc_date=d_val,
                    day_code=TimesheetDayCodeEnum(code.value),
                    worked_hours=hours,
                )
            )
    if has_sick:
        drv.needs_replacement = True

    await db.commit()
    profiles, _ = await build_driver_profiles(db, drv.branch_id)
    return next(p for p in profiles if p.id == driver_id)


@router.delete("/replacements/{equipment_id}")
async def clear_equipment_replacement(
    equipment_id: str,
    current_user: User = Depends(
        require_roles(SystemRoleEnum.admin, SystemRoleEnum.top_manager, SystemRoleEnum.fleet_manager)
    ),
    db: AsyncSession = Depends(get_db),
) -> dict:
    eq = await db.scalar(select(Equipment).where(Equipment.id == equipment_id).with_for_update())
    if eq is None:
        raise HTTPException(404, "Единица техники не найдена")
    enforce_branch_scope(current_user, eq.branch_id)
    await db.execute(
        delete(DriverEquipmentBinding).where(
            DriverEquipmentBinding.equipment_id == equipment_id,
            DriverEquipmentBinding.is_temporary_replacement.is_(True),
        )
    )
    await db.commit()
    return {"deleted": True, "equipmentId": equipment_id}


@router.get("/payroll/monthly", response_model=List[DriverPayrollMonthlyResponse])
async def list_driver_payroll_monthly(
    branch_id: str = Query(...),
    period_year: Optional[int] = Query(default=None),
    period_month: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[DriverPayrollMonthlyResponse]:
    scoped = enforce_branch_scope(current_user, branch_id)
    stmt = select(DriverPayrollMonthly).order_by(
        DriverPayrollMonthly.period_year.desc(),
        DriverPayrollMonthly.period_month.desc(),
    )
    if scoped and scoped != "all":
        stmt = stmt.where(DriverPayrollMonthly.branch_id == scoped)
    if period_year is not None:
        stmt = stmt.where(DriverPayrollMonthly.period_year == period_year)
    if period_month is not None:
        stmt = stmt.where(DriverPayrollMonthly.period_month == period_month)

    rows = (await db.execute(stmt)).scalars().all()
    drivers = (await db.execute(select(Driver))).scalars().all()
    drv_map = {d.id: d.name for d in drivers}
    return [
        DriverPayrollMonthlyResponse(
            id=str(r.id),
            branch_id=r.branch_id,
            driver_id=r.driver_id,
            driver_name=drv_map.get(r.driver_id),
            period_month=r.period_month,
            period_year=r.period_year,
            total_hours=r.total_hours,
            accrued_salary_rub=r.accrued_salary_rub,
            card_balance_rub=r.card_balance_rub,
            fuel_discrepancy_rub=r.fuel_discrepancy_rub,
            reconciled=r.reconciled,
        )
        for r in rows
    ]


@router.post("/payroll/monthly/recalculate", response_model=List[DriverPayrollMonthlyResponse])
async def recalculate_driver_payroll_monthly(
    payload: PayrollRecalculateRequest,
    current_user: User = Depends(
        require_roles(
            SystemRoleEnum.admin,
            SystemRoleEnum.top_manager,
            SystemRoleEnum.fleet_manager,
            SystemRoleEnum.accountant,
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> List[DriverPayrollMonthlyResponse]:
    scoped = enforce_branch_scope(current_user, payload.branch_id)
    drivers = (await db.execute(select(Driver).where(Driver.branch_id == scoped).order_by(Driver.name))).scalars().all()
    shifts = (
        await db.execute(
            select(ShiftReport).where(
                ShiftReport.branch_id == scoped,
                ShiftReport.period_year == payload.period_year,
                ShiftReport.period_month == payload.period_month,
            )
        )
    ).scalars().all()
    cards = (
        await db.execute(select(DriverCard).where(DriverCard.branch_id == scoped, DriverCard.is_active.is_(True)))
    ).scalars().all()
    card_by_driver = {c.driver_id: c.monthly_limit_rub for c in cards}

    txs = (
        await db.execute(
            select(DriverCardTransaction).where(
                DriverCardTransaction.branch_id == scoped,
                DriverCardTransaction.period_year == payload.period_year,
                DriverCardTransaction.period_month == payload.period_month,
            )
        )
    ).scalars().all()
    audits = (
        await db.execute(
            select(FuelAuditLog).where(
                FuelAuditLog.branch_id == scoped,
                FuelAuditLog.period_year == payload.period_year,
                FuelAuditLog.period_month == payload.period_month,
            )
        )
    ).scalars().all()

    results: List[DriverPayrollMonthlyResponse] = []
    for drv in drivers:
        drv_shifts = [s for s in shifts if s.driver_id == drv.id or s.operator_name == drv.name]
        total_hours = sum((s.work_hours for s in drv_shifts), 0.0)
        accrued_salary = sum((s.calculated_salary for s in drv_shifts), 0.0)
        spent = sum((t.amount_rub for t in txs if t.driver_id == drv.id), 0.0)
        card_limit = card_by_driver.get(drv.id, 0.0)
        card_balance = round(card_limit - spent, 2)
        fuel_disc = sum((a.deviation_rub for a in audits if a.driver_id == drv.id), 0.0)

        row = (
            await db.execute(
                select(DriverPayrollMonthly).where(
                    DriverPayrollMonthly.branch_id == scoped,
                    DriverPayrollMonthly.driver_id == drv.id,
                    DriverPayrollMonthly.period_year == payload.period_year,
                    DriverPayrollMonthly.period_month == payload.period_month,
                )
            )
        ).scalar_one_or_none()
        if not row:
            row = DriverPayrollMonthly(
                branch_id=scoped,
                driver_id=drv.id,
                period_year=payload.period_year,
                period_month=payload.period_month,
            )
            db.add(row)
        row.total_hours = total_hours
        row.accrued_salary_rub = accrued_salary
        row.card_balance_rub = card_balance
        row.fuel_discrepancy_rub = fuel_disc
        row.reconciled = payload.mark_reconciled
        await db.flush()
        results.append(
            DriverPayrollMonthlyResponse(
                id=str(row.id),
                branch_id=row.branch_id,
                driver_id=row.driver_id,
                driver_name=drv.name,
                period_month=row.period_month,
                period_year=row.period_year,
                total_hours=row.total_hours,
                accrued_salary_rub=row.accrued_salary_rub,
                card_balance_rub=row.card_balance_rub,
                fuel_discrepancy_rub=row.fuel_discrepancy_rub,
                reconciled=row.reconciled,
            )
        )

    await db.commit()
    return results

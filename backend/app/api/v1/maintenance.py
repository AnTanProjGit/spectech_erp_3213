from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import enforce_branch_scope, get_current_user, require_roles
from app.models.admin import User
from app.models.enums import SystemRoleEnum
from app.models.fleet import Equipment
from app.models.maintenance import MaintenanceLog, ServiceSchedule, SparePartUsage
from app.schemas.maintenance_subrent import (
    MaintenanceLogCreate,
    MaintenanceLogResponse,
    ServiceScheduleResponse,
    ServiceScheduleUpsert,
    SparePartUsageResponse,
)

router = APIRouter(prefix="/maintenance", tags=["Maintenance & Service Schedules"])


@router.get("/schedules", response_model=List[ServiceScheduleResponse])
async def list_service_schedules(
    branch_id: Optional[str] = Query(default="all"),
    equipment_id: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[ServiceScheduleResponse]:
    scoped = enforce_branch_scope(current_user, branch_id)
    stmt = select(ServiceSchedule)
    if scoped and scoped != "all":
        stmt = stmt.where(ServiceSchedule.branch_id == scoped)
    if equipment_id:
        stmt = stmt.where(ServiceSchedule.equipment_id == equipment_id)
    rows = (await db.execute(stmt)).scalars().all()
    eq_rows = (await db.execute(select(Equipment))).scalars().all()
    eq_map = {e.id: e for e in eq_rows}

    res: List[ServiceScheduleResponse] = []
    for s in rows:
        eq = eq_map.get(s.equipment_id)
        remaining = max(0.0, s.next_service_hours - eq.current_hours) if eq else None
        res.append(
            ServiceScheduleResponse(
                id=str(s.id),
                branch_id=s.branch_id,
                equipment_id=s.equipment_id,
                equipment_name=eq.name if eq else None,
                inventory_number=eq.inventory_number if eq else None,
                current_hours=eq.current_hours if eq else None,
                remaining_hours=remaining,
                interval_hours=s.interval_hours,
                last_service_hours=s.last_service_hours,
                next_service_hours=s.next_service_hours,
                warning_threshold_hours=s.warning_threshold_hours,
            )
        )
    return res


@router.put("/schedules/{equipment_id}", response_model=ServiceScheduleResponse)
async def upsert_service_schedule(
    equipment_id: str,
    payload: ServiceScheduleUpsert,
    current_user: User = Depends(
        require_roles(SystemRoleEnum.admin, SystemRoleEnum.top_manager, SystemRoleEnum.fleet_manager)
    ),
    db: AsyncSession = Depends(get_db),
) -> ServiceScheduleResponse:
    eq = (await db.execute(select(Equipment).where(Equipment.id == equipment_id))).scalar_one_or_none()
    if not eq:
        raise HTTPException(status_code=404, detail="Единица техники не найдена")
    if eq.branch_id != payload.branch_id:
        raise HTTPException(status_code=422, detail="Техника принадлежит другому участку")
    enforce_branch_scope(current_user, eq.branch_id)

    next_hours = (
        payload.next_service_hours
        if payload.next_service_hours is not None
        else payload.last_service_hours + payload.interval_hours
    )
    sched = (
        await db.execute(select(ServiceSchedule).where(ServiceSchedule.equipment_id == equipment_id))
    ).scalar_one_or_none()
    if sched:
        sched.interval_hours = payload.interval_hours
        sched.last_service_hours = payload.last_service_hours
        sched.next_service_hours = next_hours
        sched.warning_threshold_hours = payload.warning_threshold_hours
    else:
        sched = ServiceSchedule(
            branch_id=eq.branch_id,
            equipment_id=eq.id,
            interval_hours=payload.interval_hours,
            last_service_hours=payload.last_service_hours,
            next_service_hours=next_hours,
            warning_threshold_hours=payload.warning_threshold_hours,
        )
        db.add(sched)

    eq.next_maintenance_in_hours = max(0.0, next_hours - eq.current_hours)
    await db.commit()
    await db.refresh(sched)
    return ServiceScheduleResponse(
        id=str(sched.id),
        branch_id=sched.branch_id,
        equipment_id=sched.equipment_id,
        equipment_name=eq.name,
        inventory_number=eq.inventory_number,
        current_hours=eq.current_hours,
        remaining_hours=max(0.0, sched.next_service_hours - eq.current_hours),
        interval_hours=sched.interval_hours,
        last_service_hours=sched.last_service_hours,
        next_service_hours=sched.next_service_hours,
        warning_threshold_hours=sched.warning_threshold_hours,
    )


@router.get("/logs", response_model=List[MaintenanceLogResponse])
async def list_maintenance_logs(
    branch_id: Optional[str] = Query(default="all"),
    equipment_id: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[MaintenanceLogResponse]:
    scoped = enforce_branch_scope(current_user, branch_id)
    stmt = select(MaintenanceLog).order_by(MaintenanceLog.doc_date.desc(), MaintenanceLog.created_at.desc())
    if scoped and scoped != "all":
        stmt = stmt.where(MaintenanceLog.branch_id == scoped)
    if equipment_id:
        stmt = stmt.where(MaintenanceLog.equipment_id == equipment_id)
    logs = (await db.execute(stmt)).scalars().all()
    if not logs:
        return []

    log_ids = [l.id for l in logs]
    parts = (
        await db.execute(select(SparePartUsage).where(SparePartUsage.maintenance_log_id.in_(log_ids)))
    ).scalars().all()
    parts_by_log: Dict[int, List[SparePartUsageResponse]] = {}
    for p in parts:
        parts_by_log.setdefault(p.maintenance_log_id, []).append(
            SparePartUsageResponse(
                id=str(p.id),
                part_name=p.part_name,
                part_sku=p.part_sku,
                quantity=p.quantity,
                total_cost_rub=p.total_cost_rub,
                doc_date=p.doc_date,
            )
        )
    eq_map = {e.id: e.name for e in (await db.execute(select(Equipment))).scalars().all()}

    return [
        MaintenanceLogResponse(
            id=str(l.id),
            branch_id=l.branch_id,
            equipment_id=l.equipment_id,
            equipment_name=eq_map.get(l.equipment_id),
            doc_date=l.doc_date,
            maintenance_type=l.maintenance_type,  # type: ignore[arg-type]
            engine_hours_at_service=l.engine_hours_at_service,
            description=l.description,
            parts_cost=l.parts_cost,
            labor_cost=l.labor_cost,
            service_contractor=l.service_contractor,
            downtime_hours=l.downtime_hours,
            spare_parts=parts_by_log.get(l.id, []),
            created_at=l.created_at,
        )
        for l in logs
    ]


@router.post("/logs", response_model=MaintenanceLogResponse, status_code=status.HTTP_201_CREATED)
async def create_maintenance_log(
    payload: MaintenanceLogCreate,
    current_user: User = Depends(
        require_roles(
            SystemRoleEnum.admin,
            SystemRoleEnum.top_manager,
            SystemRoleEnum.fleet_manager,
            SystemRoleEnum.accountant,
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> MaintenanceLogResponse:
    enforce_branch_scope(current_user, payload.branch_id)
    eq = (
        await db.execute(
            select(Equipment).where(
                Equipment.id == payload.equipment_id,
                Equipment.branch_id == payload.branch_id,
            )
        )
    ).scalar_one_or_none()
    if not eq:
        raise HTTPException(status_code=422, detail="Техника не найдена на указанном участке")

    parts_sum = sum((p.total_cost_rub for p in payload.spare_parts), 0.0)
    parts_cost = payload.parts_cost if payload.parts_cost > 0 else parts_sum

    log_row = MaintenanceLog(
        branch_id=payload.branch_id,
        equipment_id=payload.equipment_id,
        doc_date=payload.doc_date,
        maintenance_type=payload.maintenance_type,
        engine_hours_at_service=payload.engine_hours_at_service,
        description=payload.description,
        parts_cost=parts_cost,
        labor_cost=payload.labor_cost,
        service_contractor=payload.service_contractor,
        downtime_hours=payload.downtime_hours,
    )
    db.add(log_row)
    await db.flush()

    created_parts: List[SparePartUsageResponse] = []
    for part in payload.spare_parts:
        sp = SparePartUsage(
            branch_id=payload.branch_id,
            maintenance_log_id=log_row.id,
            equipment_id=payload.equipment_id,
            doc_date=payload.doc_date,
            part_name=part.part_name,
            part_sku=part.part_sku,
            quantity=part.quantity,
            total_cost_rub=part.total_cost_rub,
        )
        db.add(sp)
        await db.flush()
        created_parts.append(
            SparePartUsageResponse(
                id=str(sp.id),
                part_name=sp.part_name,
                part_sku=sp.part_sku,
                quantity=sp.quantity,
                total_cost_rub=sp.total_cost_rub,
                doc_date=sp.doc_date,
            )
        )

    eq.repair_cost_month += round(parts_cost + payload.labor_cost, 2)
    eq.downtime_hours_month += payload.downtime_hours
    if payload.maintenance_type == "scheduled_to":
        sched = (
            await db.execute(select(ServiceSchedule).where(ServiceSchedule.equipment_id == eq.id))
        ).scalar_one_or_none()
        if sched:
            sched.last_service_hours = payload.engine_hours_at_service
            sched.next_service_hours = payload.engine_hours_at_service + sched.interval_hours
            eq.next_maintenance_in_hours = max(0.0, sched.next_service_hours - eq.current_hours)
        else:
            eq.next_maintenance_in_hours = 250.0

    await db.commit()
    await db.refresh(log_row)
    return MaintenanceLogResponse(
        id=str(log_row.id),
        branch_id=log_row.branch_id,
        equipment_id=log_row.equipment_id,
        equipment_name=eq.name,
        doc_date=log_row.doc_date,
        maintenance_type=log_row.maintenance_type,  # type: ignore[arg-type]
        engine_hours_at_service=log_row.engine_hours_at_service,
        description=log_row.description,
        parts_cost=log_row.parts_cost,
        labor_cost=log_row.labor_cost,
        service_contractor=log_row.service_contractor,
        downtime_hours=log_row.downtime_hours,
        spare_parts=created_parts,
        created_at=log_row.created_at,
    )

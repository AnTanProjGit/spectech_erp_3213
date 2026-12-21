from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import enforce_branch_scope, get_current_user, require_roles
from app.models.admin import User
from app.models.enums import AccountingSubjectEnum, SystemRoleEnum
from app.models.fleet import Equipment
from app.models.subrent import (
    PrivateContractor,
    SubrentContract,
    SubrentEquipment,
    SubrentSettlement,
    SubrentShift,
)
from app.schemas.maintenance_subrent import (
    PrivateContractorCreate,
    PrivateContractorResponse,
    SubrentContractCreate,
    SubrentContractResponse,
    SubrentEquipmentCreate,
    SubrentEquipmentResponse,
    SubrentSettlementPayRequest,
    SubrentSettlementResponse,
    SubrentShiftCreate,
    SubrentShiftResponse,
)

router = APIRouter(prefix="/subrent", tags=["Subrent & Private Contractors"])


@router.get("/contractors", response_model=List[PrivateContractorResponse])
async def list_contractors(
    branch_id: Optional[str] = Query(default="all"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[PrivateContractorResponse]:
    scoped = enforce_branch_scope(current_user, branch_id)
    stmt = select(PrivateContractor).order_by(PrivateContractor.name)
    if scoped and scoped != "all":
        stmt = stmt.where(PrivateContractor.branch_id == scoped)
    rows = (await db.execute(stmt)).scalars().all()
    return [
        PrivateContractorResponse(
            id=str(c.id),
            branch_id=c.branch_id,
            name=c.name,
            legal_form=c.legal_form,  # type: ignore[arg-type]
            inn=c.inn,
            phone=c.phone,
            bank_requisites=c.bank_requisites,
        )
        for c in rows
    ]


@router.post("/contractors", response_model=PrivateContractorResponse, status_code=status.HTTP_201_CREATED)
async def create_contractor(
    payload: PrivateContractorCreate,
    current_user: User = Depends(
        require_roles(SystemRoleEnum.admin, SystemRoleEnum.top_manager, SystemRoleEnum.fleet_manager)
    ),
    db: AsyncSession = Depends(get_db),
) -> PrivateContractorResponse:
    enforce_branch_scope(current_user, payload.branch_id)
    row = PrivateContractor(
        branch_id=payload.branch_id,
        name=payload.name,
        legal_form=payload.legal_form,
        inn=payload.inn,
        phone=payload.phone,
        bank_requisites=payload.bank_requisites,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return PrivateContractorResponse(
        id=str(row.id),
        branch_id=row.branch_id,
        name=row.name,
        legal_form=row.legal_form,  # type: ignore[arg-type]
        inn=row.inn,
        phone=row.phone,
        bank_requisites=row.bank_requisites,
    )


@router.get("/contracts", response_model=List[SubrentContractResponse])
async def list_subrent_contracts(
    branch_id: Optional[str] = Query(default="all"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[SubrentContractResponse]:
    scoped = enforce_branch_scope(current_user, branch_id)
    stmt = select(SubrentContract).order_by(SubrentContract.doc_date.desc())
    if scoped and scoped != "all":
        stmt = stmt.where(SubrentContract.branch_id == scoped)
    rows = (await db.execute(stmt)).scalars().all()
    contractors = {
        c.id: c.name for c in (await db.execute(select(PrivateContractor))).scalars().all()
    }
    return [
        SubrentContractResponse(
            id=str(r.id),
            branch_id=r.branch_id,
            contractor_id=str(r.contractor_id),
            contractor_name=contractors.get(r.contractor_id),
            accounting_subject=r.accounting_subject.value,
            contract_number=r.contract_number,
            doc_date=r.doc_date,
            hourly_cost_rub=r.hourly_cost_rub,
            payment_terms=r.payment_terms,
        )
        for r in rows
    ]


@router.post("/contracts", response_model=SubrentContractResponse, status_code=status.HTTP_201_CREATED)
async def create_subrent_contract(
    payload: SubrentContractCreate,
    current_user: User = Depends(
        require_roles(
            SystemRoleEnum.admin,
            SystemRoleEnum.top_manager,
            SystemRoleEnum.fleet_manager,
            SystemRoleEnum.lawyer,
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> SubrentContractResponse:
    enforce_branch_scope(current_user, payload.branch_id)
    try:
        contractor_uuid = int(payload.contractor_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Некорректный числовой ID подрядчика") from exc
    contractor = (
        await db.execute(
            select(PrivateContractor).where(
                PrivateContractor.id == contractor_uuid,
                PrivateContractor.branch_id == payload.branch_id,
            )
        )
    ).scalar_one_or_none()
    if not contractor:
        raise HTTPException(status_code=422, detail="Подрядчик не найден на указанном участке")

    dup = (
        await db.execute(select(SubrentContract).where(SubrentContract.contract_number == payload.contract_number))
    ).scalar_one_or_none()
    if dup:
        raise HTTPException(status_code=409, detail="Договор субаренды с таким номером уже существует")

    row = SubrentContract(
        branch_id=payload.branch_id,
        contractor_id=contractor_uuid,
        accounting_subject=AccountingSubjectEnum(payload.accounting_subject.value),
        contract_number=payload.contract_number,
        doc_date=payload.doc_date,
        hourly_cost_rub=payload.hourly_cost_rub,
        payment_terms=payload.payment_terms,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return SubrentContractResponse(
        id=str(row.id),
        branch_id=row.branch_id,
        contractor_id=str(row.contractor_id),
        contractor_name=contractor.name,
        accounting_subject=row.accounting_subject.value,
        contract_number=row.contract_number,
        doc_date=row.doc_date,
        hourly_cost_rub=row.hourly_cost_rub,
        payment_terms=row.payment_terms,
    )


@router.get("/equipment", response_model=List[SubrentEquipmentResponse])
async def list_subrent_equipment(
    branch_id: Optional[str] = Query(default="all"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[SubrentEquipmentResponse]:
    scoped = enforce_branch_scope(current_user, branch_id)
    stmt = select(SubrentEquipment)
    if scoped and scoped != "all":
        stmt = stmt.where(SubrentEquipment.branch_id == scoped)
    rows = (await db.execute(stmt)).scalars().all()
    contractors = {c.id: c.name for c in (await db.execute(select(PrivateContractor))).scalars().all()}
    eq_map = {e.id: e.name for e in (await db.execute(select(Equipment))).scalars().all()}
    return [
        SubrentEquipmentResponse(
            id=str(r.id),
            branch_id=r.branch_id,
            contractor_id=str(r.contractor_id),
            contractor_name=contractors.get(r.contractor_id),
            equipment_id=r.equipment_id,
            equipment_name=eq_map.get(r.equipment_id),
            purchase_hourly_rate_rub=r.purchase_hourly_rate_rub,
            target_margin_delta_rub=r.target_margin_delta_rub,
        )
        for r in rows
    ]


@router.post("/equipment", response_model=SubrentEquipmentResponse, status_code=status.HTTP_201_CREATED)
async def bind_subrent_equipment(
    payload: SubrentEquipmentCreate,
    current_user: User = Depends(
        require_roles(SystemRoleEnum.admin, SystemRoleEnum.top_manager, SystemRoleEnum.fleet_manager)
    ),
    db: AsyncSession = Depends(get_db),
) -> SubrentEquipmentResponse:
    enforce_branch_scope(current_user, payload.branch_id)
    try:
        contractor_uuid = int(payload.contractor_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Некорректный числовой ID подрядчика") from exc

    contractor = (
        await db.execute(
            select(PrivateContractor).where(
                PrivateContractor.id == contractor_uuid,
                PrivateContractor.branch_id == payload.branch_id,
            )
        )
    ).scalar_one_or_none()
    if not contractor:
        raise HTTPException(status_code=422, detail="Подрядчик не принадлежит указанному участку")

    eq = (
        await db.execute(
            select(Equipment).where(
                Equipment.id == payload.equipment_id,
                Equipment.branch_id == payload.branch_id,
            )
        )
    ).scalar_one_or_none()
    if not eq:
        raise HTTPException(status_code=422, detail="Единица техники не принадлежит указанному участку")

    row = SubrentEquipment(
        branch_id=payload.branch_id,
        contractor_id=contractor_uuid,
        equipment_id=payload.equipment_id,
        purchase_hourly_rate_rub=payload.purchase_hourly_rate_rub,
        target_margin_delta_rub=payload.target_margin_delta_rub,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return SubrentEquipmentResponse(
        id=str(row.id),
        branch_id=row.branch_id,
        contractor_id=str(row.contractor_id),
        contractor_name=contractor.name,
        equipment_id=row.equipment_id,
        equipment_name=eq.name,
        purchase_hourly_rate_rub=row.purchase_hourly_rate_rub,
        target_margin_delta_rub=row.target_margin_delta_rub,
    )


@router.get("/shifts", response_model=List[SubrentShiftResponse])
async def list_subrent_shifts(
    branch_id: Optional[str] = Query(default="all"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[SubrentShiftResponse]:
    scoped = enforce_branch_scope(current_user, branch_id)
    stmt = select(SubrentShift).order_by(SubrentShift.doc_date.desc())
    if scoped and scoped != "all":
        stmt = stmt.where(SubrentShift.branch_id == scoped)
    rows = (await db.execute(stmt)).scalars().all()
    contracts = {c.id: c.contract_number for c in (await db.execute(select(SubrentContract))).scalars().all()}
    eq_map = {e.id: e.name for e in (await db.execute(select(Equipment))).scalars().all()}
    return [
        SubrentShiftResponse(
            id=str(r.id),
            branch_id=r.branch_id,
            subrent_contract_id=str(r.subrent_contract_id),
            contract_number=contracts.get(r.subrent_contract_id),
            equipment_id=r.equipment_id,
            equipment_name=eq_map.get(r.equipment_id),
            doc_date=r.doc_date,
            worked_hours=r.worked_hours,
            subcontract_cost_rub=r.subcontract_cost_rub,
        )
        for r in rows
    ]


@router.post("/shifts", response_model=SubrentShiftResponse, status_code=status.HTTP_201_CREATED)
async def create_subrent_shift(
    payload: SubrentShiftCreate,
    current_user: User = Depends(
        require_roles(SystemRoleEnum.admin, SystemRoleEnum.top_manager, SystemRoleEnum.fleet_manager)
    ),
    db: AsyncSession = Depends(get_db),
) -> SubrentShiftResponse:
    enforce_branch_scope(current_user, payload.branch_id)
    try:
        contract_uuid = int(payload.subrent_contract_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Некорректный числовой ID договора субаренды") from exc

    contract = (
        await db.execute(
            select(SubrentContract).where(
                SubrentContract.id == contract_uuid,
                SubrentContract.branch_id == payload.branch_id,
            )
        )
    ).scalar_one_or_none()
    if not contract:
        raise HTTPException(status_code=422, detail="Договор субаренды не найден на указанном участке")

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

    cost_rub = (
        payload.subcontract_cost_rub
        if payload.subcontract_cost_rub is not None
        else round(payload.worked_hours * contract.hourly_cost_rub, 2)
    )

    row = SubrentShift(
        branch_id=payload.branch_id,
        subrent_contract_id=contract_uuid,
        equipment_id=payload.equipment_id,
        doc_date=payload.doc_date,
        worked_hours=payload.worked_hours,
        subcontract_cost_rub=cost_rub,
    )
    db.add(row)

    eq.subcontract_cost_month += cost_rub

    settlement = (
        await db.execute(
            select(SubrentSettlement).where(
                SubrentSettlement.contractor_id == contract.contractor_id,
                SubrentSettlement.subrent_contract_id == contract.id,
                SubrentSettlement.period_year == payload.doc_date.year,
                SubrentSettlement.period_month == payload.doc_date.month,
            )
        )
    ).scalar_one_or_none()
    if settlement:
        settlement.accrued_rub += cost_rub
    else:
        db.add(
            SubrentSettlement(
                branch_id=payload.branch_id,
                contractor_id=contract.contractor_id,
                subrent_contract_id=contract.id,
                period_month=payload.doc_date.month,
                period_year=payload.doc_date.year,
                accrued_rub=cost_rub,
                paid_rub=0.0,
            )
        )

    await db.commit()
    await db.refresh(row)
    return SubrentShiftResponse(
        id=str(row.id),
        branch_id=row.branch_id,
        subrent_contract_id=str(row.subrent_contract_id),
        contract_number=contract.contract_number,
        equipment_id=row.equipment_id,
        equipment_name=eq.name,
        doc_date=row.doc_date,
        worked_hours=row.worked_hours,
        subcontract_cost_rub=row.subcontract_cost_rub,
    )


@router.get("/settlements", response_model=List[SubrentSettlementResponse])
async def list_subrent_settlements(
    branch_id: Optional[str] = Query(default="all"),
    period_year: Optional[int] = Query(default=None),
    period_month: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[SubrentSettlementResponse]:
    scoped = enforce_branch_scope(current_user, branch_id)
    stmt = select(SubrentSettlement).order_by(
        SubrentSettlement.period_year.desc(), SubrentSettlement.period_month.desc()
    )
    if scoped and scoped != "all":
        stmt = stmt.where(SubrentSettlement.branch_id == scoped)
    if period_year:
        stmt = stmt.where(SubrentSettlement.period_year == period_year)
    if period_month:
        stmt = stmt.where(SubrentSettlement.period_month == period_month)
    rows = (await db.execute(stmt)).scalars().all()
    contractors = {c.id: c.name for c in (await db.execute(select(PrivateContractor))).scalars().all()}
    contracts = {c.id: c.contract_number for c in (await db.execute(select(SubrentContract))).scalars().all()}
    return [
        SubrentSettlementResponse(
            id=str(s.id),
            branch_id=s.branch_id,
            contractor_id=str(s.contractor_id),
            contractor_name=contractors.get(s.contractor_id),
            subrent_contract_id=str(s.subrent_contract_id),
            contract_number=contracts.get(s.subrent_contract_id),
            period_month=s.period_month,
            period_year=s.period_year,
            accrued_rub=s.accrued_rub,
            paid_rub=s.paid_rub,
            debt_rub=max(0.0, s.accrued_rub - s.paid_rub),
        )
        for s in rows
    ]


@router.post("/settlements/{settlement_id}/pay", response_model=SubrentSettlementResponse)
async def pay_subrent_settlement(
    settlement_id: str,
    payload: SubrentSettlementPayRequest,
    current_user: User = Depends(
        require_roles(SystemRoleEnum.admin, SystemRoleEnum.top_manager, SystemRoleEnum.accountant)
    ),
    db: AsyncSession = Depends(get_db),
) -> SubrentSettlementResponse:
    try:
        s_uuid = int(settlement_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Некорректный числовой ID взаиморасчёта") from exc
    row = (await db.execute(select(SubrentSettlement).where(SubrentSettlement.id == s_uuid))).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Запись взаиморасчёта не найдена")
    enforce_branch_scope(current_user, row.branch_id)
    row.paid_rub = round(row.paid_rub + payload.amount_rub, 2)
    await db.commit()
    await db.refresh(row)

    contractor = (
        await db.execute(select(PrivateContractor).where(PrivateContractor.id == row.contractor_id))
    ).scalar_one_or_none()
    contract = (
        await db.execute(select(SubrentContract).where(SubrentContract.id == row.subrent_contract_id))
    ).scalar_one_or_none()
    return SubrentSettlementResponse(
        id=str(row.id),
        branch_id=row.branch_id,
        contractor_id=str(row.contractor_id),
        contractor_name=contractor.name if contractor else None,
        subrent_contract_id=str(row.subrent_contract_id),
        contract_number=contract.contract_number if contract else None,
        period_month=row.period_month,
        period_year=row.period_year,
        accrued_rub=row.accrued_rub,
        paid_rub=row.paid_rub,
        debt_rub=max(0.0, row.accrued_rub - row.paid_rub),
    )

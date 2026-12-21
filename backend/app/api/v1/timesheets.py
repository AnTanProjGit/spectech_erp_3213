from binascii import Error as Base64Error
from datetime import date
from typing import List, Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import enforce_branch_scope, get_current_user, require_roles
from app.models.admin import User
from app.models.enums import ShiftStatusEnum, SystemRoleEnum
from app.models.fleet import Equipment
from app.models.forms import ShiftReport
from app.schemas.ocr import OcrMeterRequest, OcrMeterResponse, ShiftMeterBaseline
from app.services.meter_ocr import decode_image, recognize
from app.schemas.timesheets import ShiftModerateRequest, ShiftReportCreate, ShiftReportResponse
from app.services.timesheets_service import (
    approve_shift_report,
    latest_meter_baseline,
    load_shift_ocr,
    moderate_shift_report,
    serialize_shift,
    submit_shift_report,
)

router = APIRouter(prefix="/timesheets", tags=["Timesheets & ESM-7 Shift Reports"])


@router.get("/meter-baseline/{equipment_id}", response_model=ShiftMeterBaseline)
async def meter_baseline(
    equipment_id: str,
    through: date,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ShiftMeterBaseline:
    equipment = await db.get(Equipment, equipment_id)
    if equipment is None:
        raise HTTPException(404, "Техника не найдена")
    enforce_branch_scope(user, equipment.branch_id)
    return await latest_meter_baseline(db, equipment, through)


@router.post("/shifts/submit", response_model=ShiftReportResponse, status_code=status.HTTP_201_CREATED)
async def submit_shift(
    payload: ShiftReportCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ShiftReportResponse:
    enforce_branch_scope(current_user, payload.branch_id)
    return await submit_shift_report(db, payload, current_user.id)


@router.get("/shifts", response_model=List[ShiftReportResponse])
async def list_shifts(
    branch_id: Optional[str] = Query(default="all"),
    date_from: Optional[date] = Query(default=None),
    date_to: Optional[date] = Query(default=None),
    equipment_id: Optional[str] = Query(default=None),
    shift_status: Optional[ShiftStatusEnum] = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[ShiftReportResponse]:
    scoped = enforce_branch_scope(current_user, branch_id)
    stmt = select(ShiftReport).order_by(ShiftReport.doc_date.desc(), ShiftReport.created_at.desc())
    if scoped and scoped != "all":
        stmt = stmt.where(ShiftReport.branch_id == scoped)
    if date_from:
        stmt = stmt.where(ShiftReport.doc_date >= date_from)
    if date_to:
        stmt = stmt.where(ShiftReport.doc_date <= date_to)
    if equipment_id:
        stmt = stmt.where(ShiftReport.equipment_id == equipment_id)
    if shift_status:
        stmt = stmt.where(ShiftReport.status == shift_status)

    rows = (await db.execute(stmt)).scalars().all()
    eq_rows = (await db.execute(select(Equipment))).scalars().all()
    eq_map = {e.id: e.name for e in eq_rows}
    readings = await load_shift_ocr(db, [shift.id for shift in rows])
    return [serialize_shift(s, eq_map.get(s.equipment_id, ""), readings.get(s.id)) for s in rows]


@router.post("/shifts/{shift_id}/approve", response_model=ShiftReportResponse)
async def approve_shift(
    shift_id: str,
    current_user: User = Depends(
        require_roles(SystemRoleEnum.admin, SystemRoleEnum.top_manager, SystemRoleEnum.fleet_manager)
    ),
    db: AsyncSession = Depends(get_db),
) -> ShiftReportResponse:
    row = (await db.execute(select(ShiftReport).where(ShiftReport.id == shift_id))).scalar_one_or_none()
    if row:
        enforce_branch_scope(current_user, row.branch_id)
    return await approve_shift_report(db, shift_id)


@router.patch("/shifts/{shift_id}/moderate", response_model=ShiftReportResponse)
@router.post("/shifts/{shift_id}/moderate", response_model=ShiftReportResponse)
async def moderate_shift(
    shift_id: str,
    payload: ShiftModerateRequest,
    current_user: User = Depends(
        require_roles(SystemRoleEnum.admin, SystemRoleEnum.top_manager, SystemRoleEnum.fleet_manager)
    ),
    db: AsyncSession = Depends(get_db),
) -> ShiftReportResponse:
    row = (await db.execute(select(ShiftReport).where(ShiftReport.id == shift_id))).scalar_one_or_none()
    if row:
        enforce_branch_scope(current_user, row.branch_id)
    return await moderate_shift_report(db, shift_id, payload)


@router.post("/ocr-meter", response_model=OcrMeterResponse)
@router.post("/ocr-shift", response_model=OcrMeterResponse)
async def ocr_hour_meter(
    payload: OcrMeterRequest = OcrMeterRequest(),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OcrMeterResponse:
    try:
        image = decode_image(payload.image_base64)
    except (Base64Error, ValueError):
        return OcrMeterResponse(reason="unreadable")
    if not image:
        return OcrMeterResponse(reason="no_image")
    equipment = None
    if payload.equipment_id is not None:
        equipment = await db.get(Equipment, payload.equipment_id)
        if equipment is None:
            raise HTTPException(404, "Техника не найдена")
        enforce_branch_scope(user, equipment.branch_id)

    result, model = await recognize(db, image, payload.target)
    reading = result.extracted_data
    if reading and model:
        result.reading_id = uuid4()
        result.saved_at = await db.scalar(text(
            "INSERT INTO forms.meter_ocr_readings "
            "(id, user_id, equipment_id, branch_id, shift_date, target, value, confidence, model, image) "
            "VALUES (:id, :user_id, :equipment_id, :branch_id, :shift_date, :target, :value, :confidence, :model, :image) "
            "RETURNING saved_at"
        ), {
            "id": result.reading_id, "user_id": user.id, "equipment_id": payload.equipment_id,
            "branch_id": equipment.branch_id if equipment else None, "shift_date": payload.shift_date,
            "target": payload.target, "model": model, "image": image,
            "value": reading.detected_start_hours if payload.target == "start" else reading.detected_end_hours,
            "confidence": reading.hour_meter_photo_confidence,
        })
        await db.commit()
    return result

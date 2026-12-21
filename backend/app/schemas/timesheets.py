from datetime import date, datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import Field

from app.schemas.base import CamelModel, PaymentCategory, ShiftStatus


class ShiftReportCreate(CamelModel):
    branch_id: str
    equipment_id: str
    driver_id: Optional[str] = None
    operator_name: str = Field(..., max_length=150)
    driver_phone: Optional[str] = None
    card_last4: Optional[str] = Field(default=None, max_length=4)
    client_id: Optional[str] = None
    client_name: Optional[str] = Field(default=None, max_length=255)
    order_id: Optional[str] = None
    deal_id: Optional[str] = None
    site_name: str = Field(..., max_length=255)
    date: date
    shift_start_time: Optional[str] = None
    work_start_time: Optional[str] = None
    work_end_time: Optional[str] = None
    relocation_hours: Optional[float] = 0.0
    start_hours: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    end_hours: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    downtime_hours: float = Field(default=0.0, ge=0)
    downtime_reason: Optional[str] = None
    mileage_km: Optional[float] = Field(default=None, ge=0)
    trips_count: Optional[int] = Field(default=None, ge=0)
    fuel_liters_added: float = Field(..., ge=0)
    payment_category: Optional[PaymentCategory] = PaymentCategory.FUEL_OWN_TANK
    payment_target_equipment_id: Optional[str] = None
    payment_amount_rub: Optional[float] = Field(default=None, ge=0)
    subcontract_cost_rub: Optional[float] = Field(default=0.0, ge=0)
    payment_comment: Optional[str] = None
    chat_note: Optional[str] = None
    waybill_generated: bool = False
    waybill_number: Optional[str] = None
    photo_verified: bool = False
    ocr_reading_ids: list[UUID] = Field(default_factory=list, max_length=2)


class ShiftModerateRequest(CamelModel):
    operator_name: Optional[str] = None
    work_hours: Optional[float] = Field(default=None, ge=0, le=24)
    downtime_hours: Optional[float] = Field(default=None, ge=0, le=24)
    fuel_liters_added: Optional[float] = Field(default=None, ge=0)
    calculated_salary: Optional[float] = Field(default=None, ge=0)
    status: Optional[ShiftStatus] = None
    anomaly_message: Optional[str] = None
    chat_note: Optional[str] = None


class ShiftOcrReading(CamelModel):
    target: Literal["start", "stop"]
    value: float
    confidence: float
    model: str
    saved_at: datetime
    confirmed_at: datetime


class ShiftReportResponse(CamelModel):
    id: str
    branch_id: str
    shift_number: str
    date: date
    equipment_id: str
    equipment_name: str
    driver_id: Optional[str] = None
    operator_name: str
    driver_phone: Optional[str] = None
    card_last4: Optional[str] = None
    client_id: Optional[str] = None
    client_name: Optional[str] = None
    order_id: Optional[str] = None
    deal_id: Optional[str] = None
    site_name: str
    shift_start_time: Optional[str] = None
    work_start_time: Optional[str] = None
    work_end_time: Optional[str] = None
    relocation_hours: Optional[float] = None
    start_hours: float
    end_hours: float
    work_hours: float
    downtime_hours: float
    downtime_reason: Optional[str] = None
    mileage_km: Optional[float] = None
    trips_count: Optional[int] = None
    fuel_liters_added: float
    fuel_hourly_calculated: float
    payment_category: Optional[PaymentCategory] = None
    payment_target_equipment_id: Optional[str] = None
    payment_amount_rub: Optional[float] = None
    subcontract_cost_rub: Optional[float] = None
    payment_comment: Optional[str] = None
    chat_note: Optional[str] = None
    waybill_generated: Optional[bool] = None
    waybill_number: Optional[str] = None
    photo_verified: bool
    status: ShiftStatus
    anomaly_message: Optional[str] = None
    calculated_salary: float
    created_at: Optional[datetime] = None
    ocr_readings: list[ShiftOcrReading] = Field(default_factory=list)

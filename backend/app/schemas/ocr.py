from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from app.schemas.base import CamelModel


class OcrMeterRequest(CamelModel):
    image_base64: str | None = Field(default=None, max_length=11_200_000)
    equipment_type: str = "excavator"
    target: Literal["start", "stop"] = "stop"
    equipment_id: str | None = None
    shift_date: date | None = None


class OcrReading(CamelModel):
    hour_meter_photo_confidence: float
    detected_start_hours: float | None = None
    detected_end_hours: float | None = None
    status: Literal["candidate"] = "candidate"


class OcrMeterResponse(CamelModel):
    success: bool = False
    reason: Literal["no_image", "unavailable", "unreadable"] | None = None
    extracted_data: OcrReading | None = None
    reading_id: UUID | None = None
    saved_at: datetime | None = None


class OcrConfig(CamelModel):
    model: str | None = None
    min_confidence: float = Field(default=0.75, ge=0, le=1)


class OcrSettings(OcrConfig):
    database: str
    models: list[str]
    engine_available: bool
    saved_at: datetime | None = None
    model_uploaded_at: dict[str, datetime]


class ShiftMeterBaseline(CamelModel):
    start_hours: float
    source: Literal["last_shift", "equipment"]
    saved_at: datetime | None = None
    shift_date: date | None = None
    shift_number: str | None = None


class OcrPhoto(CamelModel):
    id: UUID
    equipment_id: str | None
    shift_number: str | None
    shift_date: date | None
    target: Literal["start", "stop"]
    saved_at: datetime
    image_edited_at: datetime | None
    has_edit: bool

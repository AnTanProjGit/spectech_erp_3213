import uuid
from datetime import date, datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import get_current_user, require_roles
from app.models.admin import SystemAdminConfigModel, User
from app.models.audit import AnomalyAlert, FuelAuditLog
from app.models.enums import AnomalyCategoryEnum, AnomalySeverityEnum, SystemRoleEnum
from app.models.fleet import Equipment, EquipmentTelemetryBinding, EquipmentTelemetryDaily
from app.schemas.admin_legal import (
    TelemetryConnectionTestRequest,
    TelemetryConnectionTestResponse,
    TelemetryEquipmentBinding,
    TelemetrySensorsAdminSettings,
)
from app.schemas.base import CamelModel
from app.services.connection_probe import ProbeTargetNotAllowed, probe_http_status

router = APIRouter(prefix="/telemetry", tags=["GLONASS, DUT & CAN Telemetry"])


class TelemetryWebhookPacket(CamelModel):
    equipment_id: str
    doc_date: Optional[date] = None
    can_engine_hours: float = 0.0
    gps_mileage_km: float = 0.0
    dut_fuel_consumed_l: float = 0.0
    dut_fuel_drained_l: float = 0.0
    idle_engine_minutes: int = 0
    geofence_violations: int = 0


@router.get("/settings", response_model=TelemetrySensorsAdminSettings)
async def get_telemetry_settings(
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TelemetrySensorsAdminSettings:
    cfg = (await db.execute(select(SystemAdminConfigModel).where(SystemAdminConfigModel.id == 1))).scalar_one_or_none()
    if cfg and cfg.telemetry_sensors_config:
        return TelemetrySensorsAdminSettings.model_validate(cfg.telemetry_sensors_config)
    return TelemetrySensorsAdminSettings()


@router.put("/settings", response_model=TelemetrySensorsAdminSettings)
async def update_telemetry_settings(
    payload: TelemetrySensorsAdminSettings,
    _user: User = Depends(require_roles(SystemRoleEnum.admin)),
    db: AsyncSession = Depends(get_db),
) -> TelemetrySensorsAdminSettings:
    cfg = (await db.execute(select(SystemAdminConfigModel).where(SystemAdminConfigModel.id == 1))).scalar_one_or_none()
    if not cfg:
        cfg = SystemAdminConfigModel(id=1)
        db.add(cfg)
    cfg.telemetry_sensors_config = payload.model_dump(by_alias=True)
    await db.commit()
    return payload


@router.post("/test-connection", response_model=TelemetryConnectionTestResponse, responses={
    400: {"description": "Адрес диагностики запрещён"},
    401: {"description": "Требуется авторизация"},
    403: {"description": "Нет прав на диагностику телематики"},
})
async def test_telemetry_connection(
    payload: TelemetryConnectionTestRequest,
    _user: User = Depends(require_roles(SystemRoleEnum.admin)),
) -> TelemetryConnectionTestResponse:
    checked_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    settings = get_settings()
    try:
        status = await probe_http_status(
            payload.endpoint_url, settings.telemetry_probe_urls, allow_local=settings.allow_local_network_probes,
        )
    except ProbeTargetNotAllowed as exc:
        raise HTTPException(
            status_code=400,
            detail="Адрес диагностики телематики отсутствует в списке разрешённых или запрещён сетевой политикой.",
        ) from exc
    if status is None:
        return TelemetryConnectionTestResponse(
            connected=False,
            checked_at=checked_at,
            message="Шлюз телематики недоступен из сети сервера.",
        )
    return TelemetryConnectionTestResponse(
        connected=200 <= status < 300,
        checked_at=checked_at,
        message=f"Шлюз вернул HTTP {status}. Проверка протокола датчиков выполняется отдельно.",
    )


@router.put("/bindings/{equipment_id}", response_model=TelemetryEquipmentBinding)
async def upsert_telemetry_binding(
    equipment_id: str,
    payload: TelemetryEquipmentBinding,
    _user: User = Depends(require_roles(SystemRoleEnum.admin, SystemRoleEnum.fleet_manager)),
    db: AsyncSession = Depends(get_db),
) -> TelemetryEquipmentBinding:
    eq = (await db.execute(select(Equipment).where(Equipment.id == equipment_id))).scalar_one_or_none()
    if not eq:
        raise HTTPException(status_code=404, detail="Техника не найдена")

    row = (
        await db.execute(select(EquipmentTelemetryBinding).where(EquipmentTelemetryBinding.equipment_id == equipment_id))
    ).scalar_one_or_none()
    if row:
        row.tracker_imei = payload.tracker_imei
        row.dut_enabled = payload.dut_enabled
        row.can_enabled = payload.can_enabled
        row.status = payload.status
        row.last_packet_at = datetime.now(timezone.utc)
    else:
        db.add(
            EquipmentTelemetryBinding(
                equipment_id=equipment_id,
                tracker_imei=payload.tracker_imei,
                dut_enabled=payload.dut_enabled,
                can_enabled=payload.can_enabled,
                status=payload.status,
                last_packet_at=datetime.now(timezone.utc),
            )
        )
    await db.commit()
    return payload


@router.post("/webhook")
async def ingest_telemetry_packet(
    payload: TelemetryWebhookPacket,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    eq = (await db.execute(select(Equipment).where(Equipment.id == payload.equipment_id))).scalar_one_or_none()
    if not eq:
        raise HTTPException(status_code=404, detail="Единица техники не найдена")
    d = payload.doc_date or date.today()
    daily = (
        await db.execute(
            select(EquipmentTelemetryDaily).where(
                EquipmentTelemetryDaily.equipment_id == eq.id,
                EquipmentTelemetryDaily.doc_date == d,
            )
        )
    ).scalar_one_or_none()
    if daily:
        daily.can_engine_hours = payload.can_engine_hours
        daily.gps_mileage_km = payload.gps_mileage_km
        daily.dut_fuel_consumed_l = payload.dut_fuel_consumed_l
        daily.dut_fuel_drained_l = payload.dut_fuel_drained_l
        daily.idle_engine_minutes = payload.idle_engine_minutes
        daily.geofence_violations = payload.geofence_violations
    else:
        db.add(
            EquipmentTelemetryDaily(
                branch_id=eq.branch_id,
                equipment_id=eq.id,
                doc_date=d,
                can_engine_hours=payload.can_engine_hours,
                gps_mileage_km=payload.gps_mileage_km,
                dut_fuel_consumed_l=payload.dut_fuel_consumed_l,
                dut_fuel_drained_l=payload.dut_fuel_drained_l,
                idle_engine_minutes=payload.idle_engine_minutes,
                geofence_violations=payload.geofence_violations,
            )
        )

    cfg = (await db.execute(select(SystemAdminConfigModel).where(SystemAdminConfigModel.id == 1))).scalar_one_or_none()
    drain_threshold = float(str((cfg.telemetry_sensors_config or {}).get("fuelDrainThresholdLiters", 15.0))) if cfg else 15.0
    alert_created = False
    if payload.dut_fuel_drained_l >= drain_threshold:
        alert_created = True
        db.add(
            AnomalyAlert(
                id=f"ano-{uuid.uuid4().hex[:10]}",
                branch_id=eq.branch_id,
                equipment_id=eq.id,
                severity=AnomalySeverityEnum.critical,
                category=AnomalyCategoryEnum.fuel,
                title=f"ДУТ: подозрение на слив ГСМ ({payload.dut_fuel_drained_l} л)",
                description=f"По данным телематики зафиксировано падение уровня топлива на {payload.dut_fuel_drained_l} л.",
                equipment_name=f"[{eq.inventory_number}] {eq.name}",
                doc_date=d,
                impact_rubles=round(payload.dut_fuel_drained_l * 65.0, 2),
            )
        )
        db.add(
            FuelAuditLog(
                branch_id=eq.branch_id,
                equipment_id=eq.id,
                doc_date=d,
                norm_liters=0.0,
                fact_liters=payload.dut_fuel_drained_l,
                deviation_rub=round(payload.dut_fuel_drained_l * 65.0, 2),
                driver_notified=True,
                driver_reported=False,
            )
        )

    await db.commit()
    return {"ingested": True, "alertCreated": alert_created}

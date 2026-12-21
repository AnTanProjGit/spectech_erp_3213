from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import Field

from app.schemas.base import CamelModel, EquipmentStatus, EquipmentType


class EquipmentBase(CamelModel):
    branch_id: str
    inventory_number: str = Field(..., max_length=50)
    name: str = Field(..., max_length=255)
    equipment_type: EquipmentType = Field(..., alias="type")
    brand: str = Field(..., max_length=100)
    plate_number: str = Field(..., max_length=50)
    vin: str = Field(..., max_length=32)
    year: int = Field(..., ge=1990, le=2035)
    owner: str = Field(..., max_length=255)
    purchase_price: float = Field(..., ge=0)
    current_value: float = Field(..., ge=0)
    hourly_rate: float = Field(..., ge=0)
    fuel_rate_hour: float = Field(..., ge=0)
    specs: Dict[str, Any] = Field(default_factory=dict)
    notes: Optional[str] = None


class EquipmentCreate(EquipmentBase):
    status: EquipmentStatus = EquipmentStatus.AVAILABLE
    assigned_site: Optional[str] = None
    assigned_operator: Optional[str] = None
    current_hours: float = Field(default=0.0, ge=0)
    next_maintenance_in_hours: float = Field(default=250.0, ge=0)


class EquipmentUpdate(CamelModel):
    branch_id: Optional[str] = None
    name: Optional[str] = None
    status: Optional[EquipmentStatus] = None
    assigned_site: Optional[str] = None
    assigned_operator: Optional[str] = None
    assigned_operator_id: Optional[str] = None
    hourly_rate: Optional[float] = None
    fuel_rate_hour: Optional[float] = None
    current_hours: Optional[float] = None
    month_hours: Optional[float] = None
    mileage_km_month: Optional[float] = None
    trips_month: Optional[int] = None
    fuel_cost_month: Optional[float] = None
    driver_salary_month: Optional[float] = None
    repair_cost_month: Optional[float] = None
    transport_cost_month: Optional[float] = None
    subcontract_cost_month: Optional[float] = None
    overheads_allocated: Optional[float] = None
    downtime_hours_month: Optional[float] = None
    next_maintenance_in_hours: Optional[float] = None
    notes: Optional[str] = None


class EquipmentStatusPatch(CamelModel):
    status: EquipmentStatus
    reason: Optional[str] = None
    assigned_site: Optional[str] = None


class EquipmentVariableCostsPatch(CamelModel):
    equipment_id: str
    fuel_cost_month: float = Field(..., ge=0)
    driver_salary_month: float = Field(..., ge=0)
    repair_cost_month: float = Field(..., ge=0)
    transport_cost_month: float = Field(..., ge=0)
    hourly_rate: Optional[float] = Field(default=None, ge=0)
    fuel_rate_hour: Optional[float] = Field(default=None, ge=0)
    subcontract_cost_month: Optional[float] = Field(default=None, ge=0)
    overheads_allocated: Optional[float] = Field(default=None, ge=0)


class EquipmentResponse(EquipmentBase):
    id: str
    status: EquipmentStatus
    assigned_site: Optional[str] = None
    assigned_operator: Optional[str] = None
    current_hours: float
    month_hours: float
    mileage_km_month: Optional[float] = 0.0
    trips_month: Optional[int] = None
    revenue_month: float
    fuel_cost_month: float
    driver_salary_month: float
    repair_cost_month: float
    transport_cost_month: float
    subcontract_cost_month: float = 0.0
    overheads_allocated: float
    direct_costs_month: float
    operating_profit_month: float
    margin_percent: float
    downtime_hours_month: float
    next_maintenance_in_hours: float
    created_at: Optional[datetime] = None

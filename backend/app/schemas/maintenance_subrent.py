from datetime import date, datetime
from typing import Dict, List, Literal, Optional

from pydantic import Field

from app.schemas.base import (
    AccountingSubjectId,
    CamelModel,
    EquipmentType,
    LegalDocStatus,
    SystemRoleId,
)


# ---------------------------------------------------------------------------
# Maintenance (ТО и ремонт)
# ---------------------------------------------------------------------------
MaintenanceTypeLiteral = Literal[
    "scheduled_to", "breakdown_repair", "inspection", "modernization"
]


class ServiceScheduleUpsert(CamelModel):
    branch_id: str
    interval_hours: float = Field(default=250.0, gt=0)
    last_service_hours: float = Field(default=0.0, ge=0)
    next_service_hours: Optional[float] = Field(default=None, ge=0)
    warning_threshold_hours: float = Field(default=25.0, ge=0)


class ServiceScheduleResponse(CamelModel):
    id: str
    branch_id: str
    equipment_id: str
    equipment_name: Optional[str] = None
    inventory_number: Optional[str] = None
    current_hours: Optional[float] = None
    remaining_hours: Optional[float] = None
    interval_hours: float
    last_service_hours: float
    next_service_hours: float
    warning_threshold_hours: float


class SparePartUsageItem(CamelModel):
    part_name: str = Field(..., min_length=1, max_length=255)
    part_sku: Optional[str] = Field(default=None, max_length=80)
    quantity: float = Field(default=1.0, gt=0)
    total_cost_rub: float = Field(default=0.0, ge=0)


class SparePartUsageResponse(SparePartUsageItem):
    id: str
    doc_date: date


class MaintenanceLogCreate(CamelModel):
    branch_id: str
    equipment_id: str
    doc_date: date
    maintenance_type: MaintenanceTypeLiteral
    engine_hours_at_service: float = Field(..., ge=0)
    description: str = Field(..., min_length=2)
    parts_cost: float = Field(default=0.0, ge=0)
    labor_cost: float = Field(default=0.0, ge=0)
    service_contractor: Optional[str] = Field(default=None, max_length=200)
    downtime_hours: float = Field(default=0.0, ge=0)
    spare_parts: List[SparePartUsageItem] = Field(default_factory=list)


class MaintenanceLogResponse(CamelModel):
    id: str
    branch_id: str
    equipment_id: str
    equipment_name: Optional[str] = None
    doc_date: date
    maintenance_type: MaintenanceTypeLiteral
    engine_hours_at_service: float
    description: str
    parts_cost: float
    labor_cost: float
    service_contractor: Optional[str] = None
    downtime_hours: float
    spare_parts: List[SparePartUsageResponse] = Field(default_factory=list)
    created_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Subrent (Субаренда / частные владельцы спецтехники)
# ---------------------------------------------------------------------------
ContractorLegalFormLiteral = Literal["individual", "self_employed", "ip", "ooo"]


class PrivateContractorCreate(CamelModel):
    branch_id: str
    name: str = Field(..., min_length=2, max_length=255)
    legal_form: ContractorLegalFormLiteral
    inn: Optional[str] = Field(default=None, max_length=12)
    phone: str = Field(..., min_length=5, max_length=40)
    bank_requisites: Optional[str] = None


class PrivateContractorResponse(PrivateContractorCreate):
    id: str


class SubrentContractCreate(CamelModel):
    branch_id: str
    contractor_id: str
    accounting_subject: AccountingSubjectId = AccountingSubjectId.OOO_SPECIALTECH
    contract_number: str = Field(..., min_length=2, max_length=64)
    doc_date: date
    hourly_cost_rub: float = Field(..., gt=0)
    payment_terms: Optional[str] = None


class SubrentContractResponse(SubrentContractCreate):
    id: str
    contractor_name: Optional[str] = None


class SubrentEquipmentCreate(CamelModel):
    branch_id: str
    contractor_id: str
    equipment_id: str
    purchase_hourly_rate_rub: float = Field(..., gt=0)
    target_margin_delta_rub: float = Field(default=500.0, ge=0)


class SubrentEquipmentResponse(SubrentEquipmentCreate):
    id: str
    contractor_name: Optional[str] = None
    equipment_name: Optional[str] = None


class SubrentShiftCreate(CamelModel):
    branch_id: str
    subrent_contract_id: str
    equipment_id: str
    doc_date: date
    worked_hours: float = Field(..., gt=0)
    subcontract_cost_rub: Optional[float] = Field(default=None, ge=0)


class SubrentShiftResponse(CamelModel):
    id: str
    branch_id: str
    subrent_contract_id: str
    contract_number: Optional[str] = None
    equipment_id: str
    equipment_name: Optional[str] = None
    doc_date: date
    worked_hours: float
    subcontract_cost_rub: float


class SubrentSettlementResponse(CamelModel):
    id: str
    branch_id: str
    contractor_id: str
    contractor_name: Optional[str] = None
    subrent_contract_id: str
    contract_number: Optional[str] = None
    period_month: int
    period_year: int
    accrued_rub: float
    paid_rub: float
    debt_rub: float


class SubrentSettlementPayRequest(CamelModel):
    amount_rub: float = Field(..., gt=0)


# ---------------------------------------------------------------------------
# Customers Extras (Contacts, Construction Sites, Monthly Balances)
# ---------------------------------------------------------------------------
class ClientContactCreate(CamelModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    role_title: Optional[str] = Field(default=None, max_length=100)
    phone: str = Field(..., min_length=5, max_length=40)
    max_user_id: Optional[str] = Field(default=None, max_length=100)
    is_primary: bool = False


class ClientContactResponse(ClientContactCreate):
    id: str
    client_id: str


class ConstructionSiteCreate(CamelModel):
    name: str = Field(..., min_length=2, max_length=255)
    address: str = Field(..., min_length=3)
    geo_lat: Optional[float] = None
    geo_lng: Optional[float] = None
    geofence_radius_m: int = Field(default=250, ge=20, le=10000)
    site_manager_name: Optional[str] = Field(default=None, max_length=150)
    site_manager_phone: Optional[str] = Field(default=None, max_length=40)
    requires_pass_system: bool = False


class ConstructionSiteUpdate(CamelModel):
    name: Optional[str] = Field(default=None, max_length=255)
    address: Optional[str] = None
    geo_lat: Optional[float] = None
    geo_lng: Optional[float] = None
    geofence_radius_m: Optional[int] = Field(default=None, ge=20, le=10000)
    site_manager_name: Optional[str] = Field(default=None, max_length=150)
    site_manager_phone: Optional[str] = Field(default=None, max_length=40)
    requires_pass_system: Optional[bool] = None


class ConstructionSiteResponse(ConstructionSiteCreate):
    id: str
    branch_id: str
    client_id: str


class ClientBalanceMonthlyResponse(CamelModel):
    id: str
    branch_id: str
    client_id: str
    period_month: int
    period_year: int
    opening_debt_rub: float
    accrued_rub: float
    paid_rub: float
    closing_debt_rub: float


# ---------------------------------------------------------------------------
# Fleet Categories & Tariffs
# ---------------------------------------------------------------------------
class EquipmentCategoryResponse(CamelModel):
    id: str
    code: EquipmentType
    name_ru: str
    description: Optional[str] = None


class EquipmentTariffCreate(CamelModel):
    valid_from: date
    hourly_rate_rub: float = Field(..., ge=0)
    shift_rate_rub: Optional[float] = Field(default=None, ge=0)
    fuel_norm_l_hour: float = Field(..., ge=0)
    is_active: bool = True


class EquipmentTariffResponse(EquipmentTariffCreate):
    id: str
    equipment_id: str


# ---------------------------------------------------------------------------
# Analytics Period Ledgers & Close
# ---------------------------------------------------------------------------
class BranchPeriodLedgerResponse(CamelModel):
    id: str
    branch_id: str
    period_month: int
    period_year: int
    status: str
    planned_revenue_rub: float
    closed_at: Optional[datetime] = None


class PeriodCloseRequest(CamelModel):
    branch_id: str
    period_year: int = Field(..., ge=2020, le=2050)
    period_month: int = Field(..., ge=1, le=12)
    planned_revenue_rub: Optional[float] = Field(default=None, ge=0)
    close_ledger: bool = True


# ---------------------------------------------------------------------------
# Drivers Monthly Payroll
# ---------------------------------------------------------------------------
class DriverPayrollMonthlyResponse(CamelModel):
    id: str
    branch_id: str
    driver_id: str
    driver_name: Optional[str] = None
    period_month: int
    period_year: int
    total_hours: float
    accrued_salary_rub: float
    card_balance_rub: float
    fuel_discrepancy_rub: float
    reconciled: bool


class PayrollRecalculateRequest(CamelModel):
    branch_id: str
    period_year: int = Field(..., ge=2020, le=2050)
    period_month: int = Field(..., ge=1, le=12)
    mark_reconciled: bool = False


# ---------------------------------------------------------------------------
# Closing Docs Work Act Items
# ---------------------------------------------------------------------------
class WorkActItemUpsert(CamelModel):
    shift_report_id: Optional[str] = None
    waybill_id: Optional[str] = None
    equipment_id: Optional[str] = None
    quantity: float = Field(..., gt=0)
    rate_rub: float = Field(..., ge=0)


class WorkActItemResponse(WorkActItemUpsert):
    id: str
    branch_id: str
    closing_document_id: str
    line_amount_rub: float


# ---------------------------------------------------------------------------
# Legal Disputes
# ---------------------------------------------------------------------------
class LegalDisputeCreate(CamelModel):
    branch_id: Optional[str] = None
    contract_id: Optional[str] = None
    client_id: Optional[str] = None
    doc_date: date
    claim_amount_rub: float = Field(..., ge=0)
    reason: str = Field(..., min_length=3)
    status: LegalDocStatus = LegalDocStatus.DISPUTE


class LegalDisputeUpdate(CamelModel):
    claim_amount_rub: Optional[float] = Field(default=None, ge=0)
    reason: Optional[str] = None
    status: Optional[LegalDocStatus] = None


class LegalDisputeResponse(LegalDisputeCreate):
    id: str


# ---------------------------------------------------------------------------
# Admin Users & Table Registry
# ---------------------------------------------------------------------------
class AdminUserResponse(CamelModel):
    id: str
    branch_id: Optional[str] = None
    email: str
    full_name: str
    role: SystemRoleId
    phone: Optional[str] = None
    is_active: bool
    created_at: Optional[datetime] = None


class AdminUserUpdate(CamelModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    role: Optional[SystemRoleId] = None
    branch_id: Optional[str] = None
    phone: Optional[str] = Field(default=None, max_length=40)
    is_active: Optional[bool] = None


class AdminResetPasswordRequest(CamelModel):
    new_password: str = Field(..., min_length=8)


class TableRegistryEntryResponse(CamelModel):
    id: int
    schema_name: str
    table_name: str
    full_table_name: str
    contour: str
    hierarchy_slice: str
    description: str

import io
from math import isfinite
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile
from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from openpyxl import Workbook, load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import (
    enforce_branch_scope, enforce_page_permission, get_current_user,
    has_company_branch_access, load_role_policy, require_roles,
)
from app.models.admin import User
from app.models.branch import Branch
from app.models.enums import (
    EquipmentStatusEnum,
    SystemRoleEnum,
)
from app.models.erp import RentalOrder
from app.models.fleet import Equipment
from app.models.forms import ShiftReport
from app.schemas.base import CamelModel
from app.services.analytics_service import build_consolidated_summary, serialize_equipment
from app.services.serializers import build_driver_profiles

router = APIRouter(prefix="/exchange/excel", tags=["Excel (.xlsx) Exchange"])
XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get(
    "/export",
    response_class=Response,
    responses={
        200: {"content": {XLSX_MEDIA_TYPE: {"schema": {"type": "string", "format": "binary"}}}},
        400: {"description": "Не указан участок"},
        401: {"description": "Требуется авторизация"},
        403: {"description": "Выгрузка не разрешена"},
        404: {"description": "Участок не найден"},
    },
)
async def export_excel(
    scope: Literal["all", "fleet", "shifts", "orders", "branches_summary", "timesheet_t13"] = Query(default="all"),
    branch_id: Optional[str] = Query(default=None),
    period_label: str = Query(default="Текущий месяц"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    pages = {
        "all": ("fleet", "timesheets", "rentals"),
        "fleet": ("fleet",),
        "shifts": ("timesheets",),
        "orders": ("rentals",),
        "branches_summary": ("branches",),
        "timesheet_t13": ("timesheets",),
    }
    policy = await load_role_policy(db, current_user)
    for page in pages[scope]:
        enforce_page_permission(policy, page)
    fields = (policy.fields or {}) if policy else {}
    if scope == "branches_summary" and not fields.get("canViewFinancialMargin"):
        raise HTTPException(403, "Нет доступа к финансовой сводке")
    wb = Workbook()
    default_ws = wb.active

    if scope == "branches_summary":
        if not has_company_branch_access(current_user):
            raise HTTPException(403, "Нет доступа к сводке по всем участкам")
        summary = await build_consolidated_summary(db, period_label=period_label)
        ws1 = default_ws
        ws1.title = "Прибыли по участкам"
        ws1.append(["Код", "Участок", "Техники", "В аренде", "Часы", "Выручка, ₽", "Валовая прибыль, ₽", "Опер. прибыль, ₽", "Маржа %"])
        for row in summary.branch_rows:
            ws1.append([
                row.branch_code,
                row.branch_name,
                row.equipment_count,
                row.rented_count,
                float(row.hours),
                float(row.revenue),
                float(row.gross_profit),
                float(row.operating_profit),
                row.operating_margin_pct,
            ])

        ws2 = wb.create_sheet("Расходы по филиалам")
        ws2.append(["Код", "Участок", "ГСМ, ₽", "ФОТ машинистов, ₽", "Ремонт, ₽", "Трал, ₽", "Субподряд, ₽", "Постоянные, ₽", "Накладные, ₽", "Всего расходов, ₽"])
        for row in summary.branch_rows:
            ws2.append([
                row.branch_code,
                row.branch_name,
                float(row.fuel_cost),
                float(row.salary_cost),
                float(row.repair_cost),
                float(row.transport_cost),
                float(row.subcontract_cost),
                float(row.fixed_overheads_total),
                float(row.equipment_overheads),
                float(row.total_expenses),
            ])

        ws3 = wb.create_sheet("Сводный расчёт")
        ws3.append(["Показатель", "Значение"])
        ws3.append(["Период", summary.period_label])
        ws3.append(["Единиц техники", summary.totals.equipment_count])
        ws3.append(["Отработано часов", float(summary.totals.hours)])
        ws3.append(["Общая выручка, ₽", float(summary.totals.revenue)])
        ws3.append(["Прямые расходы, ₽", float(summary.totals.direct_costs)])
        ws3.append(["Постоянные расходы, ₽", float(summary.totals.fixed_overheads_total)])
        ws3.append(["Операционная прибыль, ₽", float(summary.totals.operating_profit)])

        buf = io.BytesIO()
        wb.save(buf)
        return Response(
            content=buf.getvalue(),
            media_type=XLSX_MEDIA_TYPE,
            headers={"Content-Disposition": 'attachment; filename="branches_summary.xlsx"'},
        )

    if not branch_id or branch_id == "all":
        raise HTTPException(
            status_code=400,
            detail="Операционная выгрузка Excel разрешена строго по одному конкретному branch_id (режим 'all' запрещён)",
        )
    scoped = enforce_branch_scope(current_user, branch_id)
    if await db.get(Branch, scoped) is None:
        raise HTTPException(404, "Участок не найден")

    first_sheet_used = False

    def next_sheet(title: str):
        nonlocal first_sheet_used
        if not first_sheet_used:
            first_sheet_used = True
            default_ws.title = title
            return default_ws
        return wb.create_sheet(title)

    if scope in ("all", "fleet"):
        ws = next_sheet("Парк техники")
        fleet_headers = ["Инв. №", "Наименование", "Тип", "Гос. номер", "Статус", "Объект", "Часы мес.", "Выручка, ₽"]
        if fields.get("canViewFinancialMargin"):
            fleet_headers.append("Прибыль, ₽")
        ws.append(fleet_headers)
        eqs = (await db.execute(select(Equipment).where(Equipment.branch_id == scoped))).scalars().all()
        for eq in eqs:
            fleet_row = [
                eq.inventory_number,
                eq.name,
                eq.equipment_type.value,
                eq.plate_number,
                eq.status.value,
                eq.assigned_site or "",
                float(eq.month_hours),
                float(eq.revenue_month),
            ]
            if fields.get("canViewFinancialMargin"):
                fleet_row.append(float(serialize_equipment(eq).operating_profit_month))
            ws.append(fleet_row)

    if scope in ("all", "shifts"):
        ws = next_sheet("Смены ЭСМ-7")
        shift_headers = ["№ смены", "Дата", "Техника ID", "Машинист", "Объект", "Нач. м/ч", "Кон. м/ч", "Часы", "ГСМ, л"]
        if fields.get("canEditPayroll"):
            shift_headers.append("ЗП, ₽")
        shift_headers.append("Статус")
        ws.append(shift_headers)
        shifts = (await db.execute(select(ShiftReport).where(ShiftReport.branch_id == scoped))).scalars().all()
        for s in shifts:
            shift_row = [
                s.shift_number,
                s.doc_date.isoformat(),
                s.equipment_id,
                s.operator_name,
                s.site_name,
                float(s.start_hours),
                float(s.end_hours),
                float(s.work_hours),
                float(s.fuel_liters_added),
            ]
            if fields.get("canEditPayroll"):
                shift_row.append(float(s.calculated_salary))
            shift_row.append(s.status.value)
            ws.append(shift_row)

    if scope in ("all", "orders"):
        ws = next_sheet("Заказы-наряды")
        ws.append(["№ заказа", "Заказчик", "Техника ID", "Объект", "Начало", "Окончание", "План ч", "Факт ч", "Сумма, ₽", "Акт подписан", "Статус"])
        orders = (await db.execute(select(RentalOrder).where(RentalOrder.branch_id == scoped))).scalars().all()
        for o in orders:
            ws.append([
                o.order_number,
                o.client_name,
                o.equipment_id,
                o.site_address,
                o.doc_date.isoformat(),
                o.end_date.isoformat(),
                o.planned_hours,
                float(o.actual_hours),
                float(o.total_amount),
                "Да" if o.act_signed else "Нет",
                o.status.value,
            ])

    if scope == "timesheet_t13":
        ws = next_sheet("Табель Т-13")
        ws.append(["ID", "ФИО машиниста", "Телефон", "Карта *", "Смена", "Нужна замена", "Коды дней"])
        drivers, _ = await build_driver_profiles(db, scoped)
        for d in drivers:
            days_str = ", ".join(f"{k}:{v.value}" for k, v in sorted(d.timesheet_days.items()))
            ws.append([
                d.id,
                d.name,
                d.phone if fields.get("canViewDriverMaxPhones") else "",
                (d.card_last4 or "") if fields.get("canEditPayroll") else "",
                d.shift_roster.value,
                "Да" if d.needs_replacement else "Нет",
                days_str,
            ])

    metadata = wb.create_sheet("Участок")
    metadata.append(["branch_id", scoped])
    metadata.sheet_state = "hidden"
    buf = io.BytesIO()
    wb.save(buf)
    return Response(
        content=buf.getvalue(),
        media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="exchange_{scoped}_{scope}.xlsx"'},
    )


class ExcelImportResult(CamelModel):
    success: bool = True
    branch_id: str
    imported_units: int
    imported_shifts: int
    imported_orders: int
    mode: Literal["merge"] = "merge"


# The exported register also contains financial totals and historical readings.
# Import only the editable columns so dependent records and accounting stay consistent.
IMPORT_SHEETS = {
    "Парк техники": (Equipment, Equipment.inventory_number, ("Инв. №", "Наименование", "Тип", "Гос. номер", "Статус", "Объект", "Часы мес.")),
    "Смены ЭСМ-7": (ShiftReport, ShiftReport.shift_number, ("№ смены", "Дата", "Техника ID", "Машинист", "Объект")),
    "Заказы-наряды": (RentalOrder, RentalOrder.order_number, ("№ заказа", "Заказчик", "Техника ID", "Объект")),
}
MAX_XLSX_BYTES = 10 * 1024 * 1024


def required_text(cell: object, limit: int) -> str:
    value = str(cell).strip() if cell is not None else ""
    if not value or len(value) > limit or "\x00" in value:
        raise ValueError
    return value


async def merge_register(db: AsyncSession, workbook, title: str, branch_id: str) -> int:
    model, identifier, headers = IMPORT_SHEETS[title]
    ws = workbook[title]
    rows = ws.iter_rows(max_col=len(headers), values_only=True)
    if next(rows, ()) != headers:
        raise HTTPException(422, f"Лист «{title}»: заголовки должны совпадать с выгрузкой")
    seen = set()
    for number, row in enumerate(rows, start=2):
        if all(cell is None for cell in row):
            continue
        try:
            key = required_text(row[0], 64)
            if key in seen:
                raise HTTPException(422, f"Лист «{title}», строка {number}: повтор идентификатора")
            seen.add(key)
            record = await db.scalar(select(model).where(
                model.branch_id == branch_id, identifier == key,
            ).with_for_update())
            if record is None:
                raise HTTPException(422, f"Лист «{title}», строка {number}: запись не найдена на участке")
            if model is Equipment:
                record.name = required_text(row[1], 255)
                record.status = EquipmentStatusEnum(required_text(row[4], 32))
                record.assigned_site = required_text(row[5], 255) if row[5] is not None else None
                hours = float(row[6])
                if not isfinite(hours) or hours < 0:
                    raise ValueError
                record.month_hours = hours
            else:
                if row[2] != record.equipment_id:
                    raise HTTPException(422, f"Лист «{title}», строка {number}: техника не совпадает с записью")
                if model is ShiftReport:
                    record.operator_name = required_text(row[3], 150)
                    record.site_name = required_text(row[4], 255)
                else:
                    record.client_name = required_text(row[1], 255)
                    record.site_address = required_text(row[3], 2048)
        except (TypeError, ValueError) as exc:
            raise HTTPException(422, f"Лист «{title}», строка {number}: неверное значение или пустое поле") from exc
    return len(seen)


@router.post("/import", response_model=ExcelImportResult, responses={
    400: {"description": "Не выбран конкретный участок"},
    401: {"description": "Требуется авторизация"},
    403: {"description": "Импорт не разрешён"},
    404: {"description": "Участок не найден"},
    409: {"description": "Режим массовой замены отключён"},
    413: {"description": "Размер книги превышает лимит"},
})
async def import_excel(
    file: UploadFile = File(...),
    mode: Literal["merge", "replace"] = Form("merge"),
    branch_id: str = Form(...),
    current_user: User = Depends(
        require_roles(SystemRoleEnum.admin, SystemRoleEnum.top_manager, SystemRoleEnum.fleet_manager)
    ),
    db: AsyncSession = Depends(get_db),
) -> ExcelImportResult:
    if not branch_id or branch_id == "all":
        raise HTTPException(400, "Выберите конкретный участок для импорта")
    enforce_branch_scope(current_user, branch_id)
    branch = await db.scalar(select(Branch).where(Branch.id == branch_id).with_for_update())
    if branch is None:
        raise HTTPException(404, "Участок не найден")
    if mode == "replace":
        raise HTTPException(409, "Используйте обновление по идентификаторам. Массовая замена связанных записей недоступна.")

    raw = await file.read(MAX_XLSX_BYTES + 1)
    if len(raw) > MAX_XLSX_BYTES:
        raise HTTPException(413, "Размер книги превышает 10 МБ")
    try:
        with ZipFile(io.BytesIO(raw)) as archive:
            if sum(item.file_size for item in archive.infolist()) > 50 * 1024 * 1024:
                raise HTTPException(413, "Содержимое книги после распаковки превышает 50 МБ")
        workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except (BadZipFile, InvalidFileException, ParseError, ValueError, KeyError, OSError, IndexError) as exc:
        raise HTTPException(422, "Некорректный формат файла XLSX") from exc
    try:
        if "Участок" in workbook and workbook["Участок"]["B1"].value != branch_id:
            raise HTTPException(422, "Книга выгружена для другого участка")
        policy = await load_role_policy(db, current_user)
        counts = {}
        for title in IMPORT_SHEETS:
            if title in workbook:
                page = {"Парк техники": "fleet", "Смены ЭСМ-7": "timesheets", "Заказы-наряды": "rentals"}[title]
                enforce_page_permission(policy, page, "edit")
                counts[title] = await merge_register(db, workbook, title, branch_id)
        if not any(counts.values()):
            raise HTTPException(422, "В книге нет строк техники, смен или заказов для обновления")
        await db.commit()
        return ExcelImportResult(
            branch_id=branch_id,
            imported_units=counts.get("Парк техники", 0),
            imported_shifts=counts.get("Смены ЭСМ-7", 0),
            imported_orders=counts.get("Заказы-наряды", 0),
        )
    except ParseError as exc:
        raise HTTPException(422, "Повреждён XML листа XLSX") from exc
    finally:
        workbook.close()

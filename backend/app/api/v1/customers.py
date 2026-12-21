from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import enforce_branch_scope, get_current_user
from app.models.admin import User
from app.models.customer import (
    Client,
    ClientBalanceMonthly,
    ClientContact,
    ConstructionSite,
)
from app.models.enums import ClientTypeEnum
from app.schemas.drivers import CustomerCreate, CustomerResponse, CustomerUpdate
from app.schemas.maintenance_subrent import (
    ClientBalanceMonthlyResponse,
    ClientContactCreate,
    ClientContactResponse,
    ConstructionSiteCreate,
    ConstructionSiteResponse,
    ConstructionSiteUpdate,
)

router = APIRouter(prefix="/customers", tags=["Branch Customers Directory"])


def _serialize_client(c: Client) -> CustomerResponse:
    return CustomerResponse(
        id=str(c.id),
        primary_branch_id=c.primary_branch_id,
        client_type=c.client_type.value,
        name=c.name,
        full_name=c.full_name,
        opf=c.opf,
        inn=c.inn,
        kpp=c.kpp,
        ogrn=c.ogrn,
        legal_address=c.legal_address,
        director=c.director,
        bank_name=c.bank_name,
        bik=c.bik,
        checking_account=c.checking_account,
        corr_account=c.corr_account,
        email=c.email,
        phone=c.phone,
        is_regular_max=c.is_regular_max,
        credit_limit=c.credit_limit,
        current_debt=c.current_debt,
        reliability_score=c.reliability_score,
    )


def _serialize_contact(c: ClientContact) -> ClientContactResponse:
    return ClientContactResponse(
        id=str(c.id),
        client_id=str(c.client_id),
        full_name=c.full_name,
        role_title=c.role_title,
        phone=c.phone,
        max_user_id=c.max_user_id,
        is_primary=c.is_primary,
    )


def _serialize_site(s: ConstructionSite) -> ConstructionSiteResponse:
    return ConstructionSiteResponse(
        id=str(s.id),
        branch_id=s.branch_id,
        client_id=str(s.client_id),
        name=s.name,
        address=s.address,
        geo_lat=s.geo_lat,
        geo_lng=s.geo_lng,
        geofence_radius_m=s.geofence_radius_m,
        site_manager_name=s.site_manager_name,
        site_manager_phone=s.site_manager_phone,
        requires_pass_system=s.requires_pass_system,
    )


def _serialize_balance(b: ClientBalanceMonthly) -> ClientBalanceMonthlyResponse:
    return ClientBalanceMonthlyResponse(
        id=str(b.id),
        branch_id=b.branch_id,
        client_id=str(b.client_id),
        period_month=b.period_month,
        period_year=b.period_year,
        opening_debt_rub=b.opening_debt_rub,
        accrued_rub=b.accrued_rub,
        paid_rub=b.paid_rub,
        closing_debt_rub=b.closing_debt_rub,
    )


async def _get_scoped_client(db: AsyncSession, customer_id: str, current_user: User) -> Client:
    try:
        cust_uuid = int(customer_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Некорректный числовой ID заказчика") from exc

    client = (await db.execute(select(Client).where(Client.id == cust_uuid))).scalar_one_or_none()
    if not client:
        raise HTTPException(status_code=404, detail="Заказчик не найден")
    enforce_branch_scope(current_user, client.primary_branch_id)
    return client


@router.get("", response_model=List[CustomerResponse])
async def list_customers(
    branch_id: str = Query(...),
    search: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[CustomerResponse]:
    if branch_id == "all":
        raise HTTPException(status_code=400, detail="Справочник заказчиков строго изолирован по конкретному branch_id")
    scoped = enforce_branch_scope(current_user, branch_id)
    stmt = select(Client).where(Client.primary_branch_id == scoped).order_by(Client.name)
    if search and search.strip():
        pat = f"%{search.strip()}%"
        stmt = stmt.where(or_(Client.name.ilike(pat), Client.full_name.ilike(pat), Client.inn.ilike(pat)))
    rows = (await db.execute(stmt)).scalars().all()
    return [_serialize_client(r) for r in rows]


@router.post("", response_model=CustomerResponse, status_code=status.HTTP_201_CREATED)
async def create_customer(
    payload: CustomerCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CustomerResponse:
    enforce_branch_scope(current_user, payload.primary_branch_id)
    if payload.inn:
        dup = (
            await db.execute(
                select(Client).where(
                    Client.primary_branch_id == payload.primary_branch_id,
                    Client.inn == payload.inn,
                )
            )
        ).scalar_one_or_none()
        if dup:
            raise HTTPException(
                status_code=409,
                detail="Заказчик с таким ИНН уже заведён на этом участке",
            )
    client = Client(
        primary_branch_id=payload.primary_branch_id,
        client_type=ClientTypeEnum(payload.client_type.value),
        name=payload.name,
        full_name=payload.full_name,
        opf=payload.opf,
        inn=payload.inn,
        kpp=payload.kpp,
        ogrn=payload.ogrn,
        legal_address=payload.legal_address,
        director=payload.director,
        bank_name=payload.bank_name,
        bik=payload.bik,
        checking_account=payload.checking_account,
        corr_account=payload.corr_account,
        email=str(payload.email) if payload.email else None,
        phone=payload.phone,
        is_regular_max=payload.is_regular_max,
    )
    db.add(client)
    await db.commit()
    await db.refresh(client)
    return _serialize_client(client)


@router.patch("/{customer_id}", response_model=CustomerResponse)
async def update_customer(
    customer_id: str,
    payload: CustomerUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CustomerResponse:
    client = await _get_scoped_client(db, customer_id, current_user)

    data = payload.model_dump(exclude_unset=True)
    if "email" in data and data["email"] is not None:
        data["email"] = str(data["email"])
    for k, v in data.items():
        if hasattr(client, k):
            setattr(client, k, v)
    await db.commit()
    await db.refresh(client)
    return _serialize_client(client)


@router.get("/{customer_id}/contacts", response_model=List[ClientContactResponse])
async def list_customer_contacts(
    customer_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[ClientContactResponse]:
    client = await _get_scoped_client(db, customer_id, current_user)
    rows = (
        await db.execute(
            select(ClientContact)
            .where(ClientContact.client_id == client.id)
            .order_by(ClientContact.is_primary.desc(), ClientContact.full_name)
        )
    ).scalars().all()
    return [_serialize_contact(r) for r in rows]


@router.post("/{customer_id}/contacts", response_model=ClientContactResponse, status_code=status.HTTP_201_CREATED)
async def create_customer_contact(
    customer_id: str,
    payload: ClientContactCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ClientContactResponse:
    client = await _get_scoped_client(db, customer_id, current_user)
    row = ClientContact(
        client_id=client.id,
        full_name=payload.full_name,
        role_title=payload.role_title,
        phone=payload.phone,
        max_user_id=payload.max_user_id,
        is_primary=payload.is_primary,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _serialize_contact(row)


@router.delete("/{customer_id}/contacts/{contact_id}")
async def delete_customer_contact(
    customer_id: str,
    contact_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    client = await _get_scoped_client(db, customer_id, current_user)
    try:
        ct_uuid = int(contact_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Некорректный числовой ID контакта") from exc
    await db.execute(
        delete(ClientContact).where(ClientContact.id == ct_uuid, ClientContact.client_id == client.id)
    )
    await db.commit()
    return {"deleted": True, "contactId": contact_id}


@router.get("/{customer_id}/sites", response_model=List[ConstructionSiteResponse])
async def list_customer_sites(
    customer_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[ConstructionSiteResponse]:
    client = await _get_scoped_client(db, customer_id, current_user)
    rows = (
        await db.execute(
            select(ConstructionSite)
            .where(ConstructionSite.client_id == client.id, ConstructionSite.branch_id == client.primary_branch_id)
            .order_by(ConstructionSite.name)
        )
    ).scalars().all()
    return [_serialize_site(r) for r in rows]


@router.post("/{customer_id}/sites", response_model=ConstructionSiteResponse, status_code=status.HTTP_201_CREATED)
async def create_customer_site(
    customer_id: str,
    payload: ConstructionSiteCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConstructionSiteResponse:
    client = await _get_scoped_client(db, customer_id, current_user)
    site = ConstructionSite(
        branch_id=client.primary_branch_id,
        client_id=client.id,
        name=payload.name,
        address=payload.address,
        geo_lat=payload.geo_lat,
        geo_lng=payload.geo_lng,
        geofence_radius_m=payload.geofence_radius_m,
        site_manager_name=payload.site_manager_name,
        site_manager_phone=payload.site_manager_phone,
        requires_pass_system=payload.requires_pass_system,
    )
    db.add(site)
    await db.commit()
    await db.refresh(site)
    return _serialize_site(site)


@router.patch("/{customer_id}/sites/{site_id}", response_model=ConstructionSiteResponse)
async def update_customer_site(
    customer_id: str,
    site_id: str,
    payload: ConstructionSiteUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConstructionSiteResponse:
    client = await _get_scoped_client(db, customer_id, current_user)
    try:
        site_uuid = int(site_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Некорректный числовой ID площадки") from exc

    site = (
        await db.execute(
            select(ConstructionSite).where(
                ConstructionSite.id == site_uuid,
                ConstructionSite.client_id == client.id,
            )
        )
    ).scalar_one_or_none()
    if not site:
        raise HTTPException(status_code=404, detail="Объект/площадка не найдена")

    for k, v in payload.model_dump(exclude_unset=True).items():
        if hasattr(site, k):
            setattr(site, k, v)
    await db.commit()
    await db.refresh(site)
    return _serialize_site(site)


@router.get("/{customer_id}/balances", response_model=List[ClientBalanceMonthlyResponse])
async def list_customer_balances(
    customer_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[ClientBalanceMonthlyResponse]:
    client = await _get_scoped_client(db, customer_id, current_user)
    rows = (
        await db.execute(
            select(ClientBalanceMonthly)
            .where(ClientBalanceMonthly.client_id == client.id)
            .order_by(ClientBalanceMonthly.period_year.desc(), ClientBalanceMonthly.period_month.desc())
        )
    ).scalars().all()
    return [_serialize_balance(r) for r in rows]

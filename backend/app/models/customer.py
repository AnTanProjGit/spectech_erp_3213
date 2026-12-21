from datetime import datetime
from typing import Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    Computed,
    DateTime,
    Enum as PgEnum,
    Float,
    ForeignKey,
    Identity,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import CITEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.enums import ClientTypeEnum


class Client(Base):
    __tablename__ = "clients"
    __table_args__ = (
        UniqueConstraint("primary_branch_id", "id"),
        UniqueConstraint("primary_branch_id", "inn"),
        {"schema": "customer"},
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    primary_branch_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("branch.branches.id"), nullable=False
    )
    client_type: Mapped[ClientTypeEnum] = mapped_column(
        PgEnum(ClientTypeEnum, name="client_type_enum", create_type=False),
        default=ClientTypeEnum.legal_entity,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[Optional[str]] = mapped_column(String(350))
    opf: Mapped[Optional[str]] = mapped_column(String(32))
    inn: Mapped[Optional[str]] = mapped_column(String(12))
    kpp: Mapped[Optional[str]] = mapped_column(String(9))
    ogrn: Mapped[Optional[str]] = mapped_column(String(15))
    legal_address: Mapped[Optional[str]] = mapped_column(Text)
    director: Mapped[Optional[str]] = mapped_column(String(150))
    bank_name: Mapped[Optional[str]] = mapped_column(String(255))
    bik: Mapped[Optional[str]] = mapped_column(String(9))
    checking_account: Mapped[Optional[str]] = mapped_column(String(32))
    corr_account: Mapped[Optional[str]] = mapped_column(String(32))
    email: Mapped[Optional[str]] = mapped_column(CITEXT)
    phone: Mapped[Optional[str]] = mapped_column(String(40))
    credit_limit: Mapped[float] = mapped_column(Float, default=2000000.0, nullable=False)
    current_debt: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    reliability_score: Mapped[int] = mapped_column(SmallInteger, default=85, nullable=False)
    is_regular_max: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ClientContact(Base):
    __tablename__ = "client_contacts"
    __table_args__ = {"schema": "customer"}

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    client_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("customer.clients.id", ondelete="CASCADE"), nullable=False
    )
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    role_title: Mapped[Optional[str]] = mapped_column(String(100))
    phone: Mapped[str] = mapped_column(String(40), nullable=False)
    max_user_id: Mapped[Optional[str]] = mapped_column(String(100))
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class ConstructionSite(Base):
    __tablename__ = "construction_sites"
    __table_args__ = (
        UniqueConstraint("branch_id", "id"),
        {"schema": "customer"},
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    branch_id: Mapped[str] = mapped_column(String(64), ForeignKey("branch.branches.id"), nullable=False)
    client_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    address: Mapped[str] = mapped_column(Text, nullable=False)
    geo_lat: Mapped[Optional[float]] = mapped_column(Float)
    geo_lng: Mapped[Optional[float]] = mapped_column(Float)
    geofence_radius_m: Mapped[int] = mapped_column(Integer, default=250, nullable=False)
    site_manager_name: Mapped[Optional[str]] = mapped_column(String(150))
    site_manager_phone: Mapped[Optional[str]] = mapped_column(String(40))
    requires_pass_system: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class ClientBalanceMonthly(Base):
    __tablename__ = "client_balances_monthly"
    __table_args__ = (
        UniqueConstraint("branch_id", "client_id", "period_year", "period_month"),
        {"schema": "customer"},
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    branch_id: Mapped[str] = mapped_column(String(64), ForeignKey("branch.branches.id"), nullable=False)
    client_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    period_month: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    period_year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    opening_debt_rub: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    accrued_rub: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    paid_rub: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    closing_debt_rub: Mapped[float] = mapped_column(
        Float,
        Computed("opening_debt_rub + accrued_rub - paid_rub", persisted=True),
    )

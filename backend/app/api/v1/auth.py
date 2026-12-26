import hmac
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    create_token,
    decode_token,
    get_active_token_user,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)
from app.models.admin import RoleAccessPolicy, User
from app.models.enums import SystemRoleEnum
from app.schemas.admin_legal import RoleAccessFieldsPolicy, RoleAccessPolicySchema
from app.schemas.base import CamelModel, SystemRoleId

router = APIRouter(prefix="/auth", tags=["Auth & RBAC"])


class LoginRequest(CamelModel):
    username: str = Field(..., min_length=3)
    password: str = Field(..., min_length=1)


class RefreshRequest(CamelModel):
    refresh_token: str = Field(..., min_length=10)


class RegisterUserRequest(CamelModel):
    email: EmailStr
    password: str = Field(..., min_length=8)
    full_name: str = Field(..., min_length=2, max_length=150)
    role: SystemRoleId = SystemRoleId.FLEET_MANAGER
    branch_id: Optional[str] = "branch-hq"
    phone: Optional[str] = None


class BootstrapPasswordRequest(CamelModel):
    email: EmailStr
    new_password: str = Field(..., min_length=8)
    setup_token: str = Field(..., min_length=8)


class UserBrief(CamelModel):
    id: str
    email: str
    full_name: str
    role: SystemRoleId
    branch_id: Optional[str] = None


class AuthTokensResponse(CamelModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserBrief


class RefreshTokensResponse(CamelModel):
    access_token: str
    refresh_token: str


PLACEHOLDER_PASSWORD_HASH = "$2b$12$e80yq9k4k4GqVnN5L7uNqeO6W9Jb8F9l.Nn7S1x1Z6e9w8f0d7e6u"


@router.post("/login", response_model=AuthTokensResponse)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)) -> AuthTokensResponse:
    settings = get_settings()
    user = (await db.execute(select(User).where(User.email == payload.username.strip()))).scalar_one_or_none()
    if user and user.is_active and user.hashed_password == PLACEHOLDER_PASSWORD_HASH:
        if settings.app_env != "production":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Пароль ещё не задан (в БД стоит заглушка из миграции). Откройте «Первичная установка пароля» ниже и задайте пароль через BOOTSTRAP_SETUP_TOKEN из backend/.env.",
            )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Неверный логин или пароль")
    if not user or not user.is_active or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный логин или пароль",
        )
    role_val = user.role.value
    access_token = create_token(str(user.id), role_val, user.branch_id, "access")
    refresh_token = create_token(str(user.id), role_val, user.branch_id, "refresh")
    return AuthTokensResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.access_token_expire_minutes * 60,
        user=UserBrief(
            id=str(user.id),
            email=user.email,
            full_name=user.full_name,
            role=SystemRoleId(role_val),
            branch_id=user.branch_id,
        ),
    )


@router.post("/refresh", response_model=RefreshTokensResponse)
async def refresh_tokens(payload: RefreshRequest, db: AsyncSession = Depends(get_db)) -> RefreshTokensResponse:
    decoded = decode_token(payload.refresh_token)
    if decoded.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Ожидается refresh-токен")
    user = await get_active_token_user(db, decoded)
    return RefreshTokensResponse(
        access_token=create_token(str(user.id), user.role.value, user.branch_id, "access"),
        refresh_token=create_token(str(user.id), user.role.value, user.branch_id, "refresh"),
    )


class CurrentUserResponse(CamelModel):
    user: UserBrief
    policy: RoleAccessPolicySchema | None


@router.get("/me")
async def get_me(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CurrentUserResponse:
    policy_row = (
        await db.execute(select(RoleAccessPolicy).where(RoleAccessPolicy.role_code == current_user.role))
    ).scalar_one_or_none()
    policy_dto = None
    if policy_row:
        policy_dto = RoleAccessPolicySchema(
            role=SystemRoleId(policy_row.role_code.value),
            label=policy_row.label,
            description=policy_row.description,
            pages=policy_row.pages or {},
            fields=RoleAccessFieldsPolicy.model_validate(policy_row.fields or {}),
        )
    return CurrentUserResponse(
        user=UserBrief(
            id=str(current_user.id),
            email=current_user.email,
            full_name=current_user.full_name,
            role=SystemRoleId(current_user.role.value),
            branch_id=current_user.branch_id,
        ),
        policy=policy_dto,
    )


@router.post("/register", response_model=UserBrief, status_code=status.HTTP_201_CREATED)
async def register_user(
    payload: RegisterUserRequest,
    _admin: User = Depends(require_roles(SystemRoleEnum.admin)),
    db: AsyncSession = Depends(get_db),
) -> UserBrief:
    existing = (await db.execute(select(User).where(User.email == str(payload.email)))).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail="Пользователь с таким email уже существует")
    user = User(
        email=str(payload.email),
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name,
        role=SystemRoleEnum(payload.role.value),
        branch_id=payload.branch_id,
        phone=payload.phone,
        is_active=True,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return UserBrief(
        id=str(user.id),
        email=user.email,
        full_name=user.full_name,
        role=SystemRoleId(user.role.value),
        branch_id=user.branch_id,
    )


class BootstrapStatusResponse(CamelModel):
    bootstrap_enabled: bool
    users_count: int


@router.get("/bootstrap-status")
async def get_bootstrap_status(db: AsyncSession = Depends(get_db)) -> BootstrapStatusResponse:
    settings = get_settings()
    if settings.app_env == "production":
        return BootstrapStatusResponse(bootstrap_enabled=False, users_count=0)
    expected_token = settings.bootstrap_setup_token.strip()
    users_count = await db.scalar(select(func.count(User.id))) or 0
    return BootstrapStatusResponse(bootstrap_enabled=bool(expected_token), users_count=int(users_count))


@router.post("/bootstrap-password")
async def bootstrap_initial_password(
    payload: BootstrapPasswordRequest, db: AsyncSession = Depends(get_db)
) -> dict:
    """Allows initial local deployment password setup only when BOOTSTRAP_SETUP_TOKEN env var is set."""
    settings = get_settings()
    expected_token = settings.bootstrap_setup_token.strip()
    if settings.app_env == "production" or not expected_token or not hmac.compare_digest(
        payload.setup_token.encode("utf-8"), expected_token.encode("utf-8"),
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Недействительный токен первичной настройки",
        )
    user = await db.scalar(select(User).where(User.email == str(payload.email)).with_for_update())
    if not user:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    if user.hashed_password != PLACEHOLDER_PASSWORD_HASH:
        raise HTTPException(409, "Первичный пароль уже установлен")
    user.hashed_password = hash_password(payload.new_password)
    await db.commit()
    return {"success": True, "email": user.email}

from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, Iterable, Optional

import bcrypt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.models.admin import RoleAccessPolicy, User
from app.models.enums import SystemRoleEnum

bearer_scheme = HTTPBearer(auto_error=False)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    if not plain_password or not hashed_password:
        return False
    password_bytes = plain_password.encode("utf-8")
    if len(password_bytes) > 72:
        return False
    try:
        return bcrypt.checkpw(password_bytes, hashed_password.encode("utf-8"))
    except ValueError:
        return False


def hash_password(password: str) -> str:
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > 72:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Пароль не должен превышать 72 байта в кодировке UTF-8",
        )
    return bcrypt.hashpw(password_bytes, bcrypt.gensalt(rounds=12)).decode("utf-8")


def create_token(
    subject: str,
    role: str,
    branch_id: Optional[str],
    token_type: str = "access",
    expires_delta: Optional[timedelta] = None,
) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    if expires_delta is None:
        expires_delta = (
            timedelta(minutes=settings.access_token_expire_minutes)
            if token_type == "access"
            else timedelta(days=settings.refresh_token_expire_days)
        )
    payload: Dict[str, Any] = {
        "sub": subject,
        "role": role,
        "branch_id": branch_id,
        "type": token_type,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> Dict[str, Any]:
    settings = get_settings()
    try:
        return jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Недействительный или истёкший токен авторизации",
        ) from exc


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Требуется авторизация (Authorization: Bearer)",
        )
    payload = decode_token(credentials.credentials)
    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Ожидается access-токен",
        )
    return await get_active_token_user(db, payload)


async def get_active_token_user(db: AsyncSession, payload: Dict[str, Any]) -> User:
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Токен не содержит идентификатор пользователя",
        )
    try:
        user_uuid = int(str(user_id))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Некорректный формат идентификатора пользователя в токене",
        ) from exc
    result = await db.execute(select(User).where(User.id == user_uuid))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Пользователь не найден или деактивирован",
        )
    return user


def require_roles(*allowed_roles: SystemRoleEnum) -> Callable:
    allowed_values = {r.value if isinstance(r, SystemRoleEnum) else r for r in allowed_roles}

    async def _guard(user: User = Depends(get_current_user)) -> User:
        role_val = user.role.value if hasattr(user.role, "value") else str(user.role)
        if role_val not in allowed_values:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Недостаточно прав роли для выполнения операции",
            )
        return user

    return _guard


async def load_role_policy(db: AsyncSession, user: User) -> RoleAccessPolicy | None:
    return await db.scalar(select(RoleAccessPolicy).where(RoleAccessPolicy.role_code == user.role))


def can_view_page(policy: RoleAccessPolicy | None, page: str) -> bool:
    return policy is not None and (policy.pages or {}).get(page) in {"view", "edit"}


def enforce_page_permission(
    policy: RoleAccessPolicy | None, page: str, min_level: str = "view",
) -> None:
    actual = (policy.pages or {}).get(page, "hidden") if policy else "hidden"
    allowed = {"view", "edit"} if min_level == "view" else {"edit"}
    if actual not in allowed:
        raise HTTPException(403, f"Доступ к разделу '{page}' запрещён вашей ролью")


def require_permission(
    page: Optional[str] = None,
    min_level: str = "view",
    field: Optional[str] = None,
) -> Callable:
    async def _permission_guard(
        user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> User:
        policy = await load_role_policy(db, user)
        if not policy:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Политика доступа роли не настроена",
            )
        if page:
            enforce_page_permission(policy, page, min_level)
        if field:
            if not bool((policy.fields or {}).get(field, False)):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Нет разрешения '{field}' для данной операции",
                )
        return user

    return _permission_guard


def has_company_branch_access(user: User) -> bool:
    role_val = user.role.value if hasattr(user.role, "value") else str(user.role)
    return role_val in {
        SystemRoleEnum.admin.value,
        SystemRoleEnum.top_manager.value,
        SystemRoleEnum.accountant.value,
        SystemRoleEnum.lawyer.value,
    }


def enforce_branch_scope(user: User, target_branch_id: Optional[str]) -> Optional[str]:
    """Enforces branch isolation for users without company-wide access."""
    if has_company_branch_access(user):
        return target_branch_id
    if not user.branch_id or target_branch_id not in (None, "all", user.branch_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Доступ к данным другого участка запрещён политикой изоляции",
        )
    return user.branch_id

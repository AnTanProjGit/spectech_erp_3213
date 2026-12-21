from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, UploadFile
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user, hash_password, require_roles
from app.models.admin import RoleAccessPolicy, SystemAdminConfigModel, TableRegistry, User
from app.models.enums import SystemRoleEnum
from app.schemas.admin_legal import (
    ConfirmationGatePatch,
    LlmAdminSettings,
    RagBaseAdminSettings,
    RoleAccessPolicySchema,
    SystemAdminConfigSchema,
    TableViewSettings,
)
from app.schemas.base import SystemRoleId, TableViewId
from app.schemas.maintenance_subrent import (
    AdminResetPasswordRequest,
    AdminUserResponse,
    AdminUserUpdate,
    TableRegistryEntryResponse,
)
from app.schemas.ocr import OcrConfig, OcrPhoto, OcrSettings
from app.services import meter_ocr
from app.services.serializers import load_admin_config

router = APIRouter(prefix="/admin", tags=["System Administration & RBAC"])

ocr_admin = Depends(require_roles(SystemRoleEnum.admin))


@router.get("/ocr", response_model=OcrSettings)
async def get_ocr_settings(_user: User = ocr_admin, db: AsyncSession = Depends(get_db)) -> OcrSettings:
    return await meter_ocr.settings(db)


@router.put("/ocr", response_model=OcrSettings)
async def save_ocr_settings(
    payload: OcrConfig, _user: User = ocr_admin, db: AsyncSession = Depends(get_db),
) -> OcrSettings:
    if payload.model is not None and payload.model not in (await meter_ocr.settings(db)).models:
        raise HTTPException(422, "Выберите загруженную модель")
    await db.execute(text(
        "INSERT INTO meta.meter_ocr_config (id, model, min_confidence) VALUES (1, :model, :min_confidence) "
        "ON CONFLICT (id) DO UPDATE SET model = EXCLUDED.model, "
        "min_confidence = EXCLUDED.min_confidence, saved_at = now()"
    ), payload.model_dump())
    await db.commit()
    return await meter_ocr.settings(db)


@router.post("/ocr/models", response_model=OcrSettings, status_code=201)
async def upload_ocr_model(
    file: UploadFile, _user: User = ocr_admin, db: AsyncSession = Depends(get_db),
) -> OcrSettings:
    filename = file.filename or ""
    if not filename.endswith(".traineddata") or not meter_ocr.MODEL_NAME.fullmatch(filename[:-12]):
        raise HTTPException(422, "Укажите файл Tesseract .traineddata")
    content = await file.read(meter_ocr.MAX_MODEL_BYTES + 1)
    if not content or len(content) > meter_ocr.MAX_MODEL_BYTES:
        raise HTTPException(422, "Допустим непустой файл размером до 64 МБ")
    inserted = await db.scalar(text(
        "INSERT INTO meta.meter_ocr_models (name, weights) VALUES (:name, :weights) "
        "ON CONFLICT (name) DO NOTHING RETURNING name"
    ), {"name": filename[:-12], "weights": content})
    if inserted is None:
        raise HTTPException(409, "Модель с таким именем уже загружена")
    await db.commit()
    return await meter_ocr.settings(db)


@router.get("/ocr/photos", response_model=list[OcrPhoto])
async def list_ocr_photos(
    offset: int = Query(0, ge=0), _user: User = ocr_admin, db: AsyncSession = Depends(get_db),
) -> list[OcrPhoto]:
    rows = (await db.execute(text(
        "SELECT r.id, r.equipment_id, s.shift_number, r.shift_date, r.target, r.saved_at, "
        "r.image_edited_at, r.edited_image IS NOT NULL AS has_edit "
        "FROM forms.meter_ocr_readings r LEFT JOIN forms.shift_reports s ON s.id = r.shift_id "
        "ORDER BY r.saved_at DESC, r.id DESC LIMIT 21 OFFSET :offset"
    ), {"offset": offset})).mappings()
    return [OcrPhoto.model_validate(dict(row)) for row in rows]


def ocr_photo_media_type(image: bytes) -> str | None:
    if image.startswith(bytes.fromhex("89504e470d0a1a0a")):
        return "image/png"
    if image.startswith(bytes.fromhex("ffd8ff")):
        return "image/jpeg"
    return None


@router.get("/ocr/photos/{reading_id}", response_class=Response)
async def get_ocr_photo(
    reading_id: UUID, original: bool = False,
    _user: User = ocr_admin, db: AsyncSession = Depends(get_db),
) -> Response:
    image = await db.scalar(text(
        "SELECT CASE WHEN :original THEN image ELSE COALESCE(edited_image, image) END "
        "FROM forms.meter_ocr_readings WHERE id = :id"
    ), {"id": reading_id, "original": original})
    if image is None:
        raise HTTPException(404, "Фото OCR не найдено")
    return Response(image, media_type=ocr_photo_media_type(image) or "application/octet-stream",
                    headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


async def update_ocr_photo(db: AsyncSession, reading_id: UUID, user_id: int, image: bytes | None) -> None:
    updated = await db.scalar(text(
        "UPDATE forms.meter_ocr_readings SET edited_image = :image, image_edited_at = now(), "
        "image_edited_by = :user_id WHERE id = :id RETURNING id"
    ), {"image": image, "user_id": user_id, "id": reading_id})
    if updated is None:
        raise HTTPException(404, "Фото OCR не найдено")
    await db.commit()


@router.put("/ocr/photos/{reading_id}", status_code=204)
async def replace_ocr_photo(
    reading_id: UUID, file: UploadFile, user: User = ocr_admin, db: AsyncSession = Depends(get_db),
) -> Response:
    image = await file.read(meter_ocr.MAX_IMAGE_BYTES + 1)
    if len(image) > meter_ocr.MAX_IMAGE_BYTES or ocr_photo_media_type(image) is None:
        raise HTTPException(422, "Выберите фото JPEG или PNG размером до 8 МБ")
    await update_ocr_photo(db, reading_id, user.id, image)
    return Response(status_code=204)


@router.delete("/ocr/photos/{reading_id}/edit", status_code=204)
async def restore_ocr_photo(
    reading_id: UUID, user: User = ocr_admin, db: AsyncSession = Depends(get_db),
) -> Response:
    await update_ocr_photo(db, reading_id, user.id, None)
    return Response(status_code=204)


async def _get_or_create_cfg(db: AsyncSession) -> SystemAdminConfigModel:
    cfg = (await db.execute(select(SystemAdminConfigModel).where(SystemAdminConfigModel.id == 1))).scalar_one_or_none()
    if not cfg:
        cfg = SystemAdminConfigModel(id=1)
        db.add(cfg)
        await db.flush()
    return cfg


@router.get("/config", response_model=SystemAdminConfigSchema)
async def get_admin_config(
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SystemAdminConfigSchema:
    return await load_admin_config(db)


@router.put("/config", response_model=SystemAdminConfigSchema)
async def save_admin_config(
    payload: SystemAdminConfigSchema,
    _user: User = Depends(require_roles(SystemRoleEnum.admin)),
    db: AsyncSession = Depends(get_db),
) -> SystemAdminConfigSchema:
    cfg = await _get_or_create_cfg(db)
    cfg.tables_config = {k.value: v.model_dump(by_alias=True) for k, v in payload.tables.items()}
    cfg.llm_config = payload.llm.model_dump(by_alias=True)
    cfg.rag_config = payload.knowledge_rag.model_dump(by_alias=True)
    cfg.telemetry_sensors_config = payload.telemetry_sensors.model_dump(by_alias=True)
    cfg.admin_confirmation_allowed = payload.admin_confirmation_allowed

    for rid, pol in payload.access_policies.items():
        enum_role = SystemRoleEnum(rid.value)
        row = (
            await db.execute(select(RoleAccessPolicy).where(RoleAccessPolicy.role_code == enum_role))
        ).scalar_one_or_none()
        if not row:
            row = RoleAccessPolicy(role_code=enum_role)
            db.add(row)
        row.label = pol.label
        row.description = pol.description
        row.pages = {k: v.value for k, v in pol.pages.items()}
        row.fields = pol.fields.model_dump(by_alias=True)

    await db.commit()
    return await load_admin_config(db)


@router.put("/roles/{role_id}", response_model=RoleAccessPolicySchema)
async def update_role_policy(
    role_id: SystemRoleId,
    payload: RoleAccessPolicySchema,
    _user: User = Depends(require_roles(SystemRoleEnum.admin)),
    db: AsyncSession = Depends(get_db),
) -> RoleAccessPolicySchema:
    enum_role = SystemRoleEnum(role_id.value)
    row = (
        await db.execute(select(RoleAccessPolicy).where(RoleAccessPolicy.role_code == enum_role))
    ).scalar_one_or_none()
    if not row:
        row = RoleAccessPolicy(role_code=enum_role)
        db.add(row)
    row.label = payload.label
    row.description = payload.description
    row.pages = {k: v.value for k, v in payload.pages.items()}
    row.fields = payload.fields.model_dump(by_alias=True)
    await db.commit()
    return payload


@router.put("/tables/{table_id}", response_model=TableViewSettings)
async def update_table_settings(
    table_id: TableViewId,
    payload: TableViewSettings,
    _user: User = Depends(require_roles(SystemRoleEnum.admin, SystemRoleEnum.top_manager)),
    db: AsyncSession = Depends(get_db),
) -> TableViewSettings:
    cfg = await _get_or_create_cfg(db)
    tables = dict(cfg.tables_config or {})
    tables[table_id.value] = payload.model_dump(by_alias=True)
    cfg.tables_config = tables
    await db.commit()
    return payload


@router.put("/llm", response_model=LlmAdminSettings)
async def update_llm_settings(
    payload: LlmAdminSettings,
    _user: User = Depends(require_roles(SystemRoleEnum.admin)),
    db: AsyncSession = Depends(get_db),
) -> LlmAdminSettings:
    cfg = await _get_or_create_cfg(db)
    cfg.llm_config = payload.model_dump(by_alias=True)
    await db.commit()
    return payload


@router.put("/rag", response_model=RagBaseAdminSettings)
async def update_rag_settings(
    payload: RagBaseAdminSettings,
    _user: User = Depends(require_roles(SystemRoleEnum.admin)),
    db: AsyncSession = Depends(get_db),
) -> RagBaseAdminSettings:
    cfg = await _get_or_create_cfg(db)
    cfg.rag_config = payload.model_dump(by_alias=True)
    await db.commit()
    return payload


@router.patch("/confirmation-gate")
async def patch_confirmation_gate(
    payload: ConfirmationGatePatch,
    _user: User = Depends(require_roles(SystemRoleEnum.admin)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    cfg = await _get_or_create_cfg(db)
    cfg.admin_confirmation_allowed = payload.admin_confirmation_allowed
    await db.commit()
    return {"adminConfirmationAllowed": cfg.admin_confirmation_allowed}


def _serialize_admin_user(u: User) -> AdminUserResponse:
    return AdminUserResponse(
        id=str(u.id),
        branch_id=u.branch_id,
        email=u.email,
        full_name=u.full_name,
        role=SystemRoleId(u.role.value),
        phone=u.phone,
        is_active=u.is_active,
        created_at=u.created_at,
    )


@router.get("/users", response_model=List[AdminUserResponse])
async def list_admin_users(
    _admin: User = Depends(require_roles(SystemRoleEnum.admin)),
    db: AsyncSession = Depends(get_db),
) -> List[AdminUserResponse]:
    rows = (await db.execute(select(User).order_by(User.created_at, User.full_name))).scalars().all()
    return [_serialize_admin_user(r) for r in rows]


@router.patch("/users/{user_id}", response_model=AdminUserResponse)
async def update_admin_user(
    user_id: str,
    payload: AdminUserUpdate,
    _admin: User = Depends(require_roles(SystemRoleEnum.admin)),
    db: AsyncSession = Depends(get_db),
) -> AdminUserResponse:
    try:
        u_uuid = int(user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Некорректный числовой ID пользователя") from exc

    user = (await db.execute(select(User).where(User.id == u_uuid))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Пользователь не найден")

    data = payload.model_dump(exclude_unset=True)
    if "role" in data and data["role"] is not None:
        user.role = SystemRoleEnum(data.pop("role").value if hasattr(data["role"], "value") else data.pop("role"))
    for k, v in data.items():
        if hasattr(user, k):
            setattr(user, k, v)
    await db.commit()
    await db.refresh(user)
    return _serialize_admin_user(user)


@router.post("/users/{user_id}/reset-password")
async def reset_admin_user_password(
    user_id: str,
    payload: AdminResetPasswordRequest,
    _admin: User = Depends(require_roles(SystemRoleEnum.admin)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    try:
        u_uuid = int(user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Некорректный числовой ID пользователя") from exc

    user = (await db.execute(select(User).where(User.id == u_uuid))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Пользователь не найден")

    user.hashed_password = hash_password(payload.new_password)
    await db.commit()
    return {"success": True, "userId": str(user.id), "email": user.email}


@router.get("/table-registry", response_model=List[TableRegistryEntryResponse])
async def list_table_registry(
    contour: Optional[str] = None,
    _user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[TableRegistryEntryResponse]:
    stmt = select(TableRegistry).order_by(TableRegistry.id)
    if contour:
        stmt = stmt.where(TableRegistry.contour == contour)
    rows = (await db.execute(stmt)).scalars().all()
    return [
        TableRegistryEntryResponse(
            id=r.id,
            schema_name=r.schema_name,
            table_name=r.table_name,
            full_table_name=r.full_table_name,
            contour=r.contour,
            hierarchy_slice=r.hierarchy_slice,
            description=r.description,
        )
        for r in rows
    ]

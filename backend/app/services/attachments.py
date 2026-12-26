from io import BytesIO
from zipfile import BadZipFile, ZipFile

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.crm_erp import ChatAttachment

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MIME_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".txt": "text/plain",
}
SELECT_METADATA = (
    "SELECT id, branch_id, name, octet_length(content) AS size, mime_type, category "
    "FROM crm.attachments WHERE id = :id"
)


def matches_type(ext: str, content: bytes) -> bool:
    if ext == ".png":
        return content.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in {".jpg", ".jpeg"}:
        return content.startswith(b"\xff\xd8\xff")
    if ext == ".webp":
        return content.startswith(b"RIFF") and content[8:12] == b"WEBP"
    if ext == ".pdf":
        return content.startswith(b"%PDF-")
    if ext == ".txt":
        try:
            return "\x00" not in content.decode("utf-8-sig")
        except UnicodeDecodeError:
            return False
    if ext in {".docx", ".xlsx"}:
        try:
            with ZipFile(BytesIO(content)) as archive:
                required = "word/document.xml" if ext == ".docx" else "xl/workbook.xml"
                names = set(archive.namelist())
                return {required, "[Content_Types].xml"} <= names
        except (BadZipFile, ValueError):
            return False
    return False


async def resolve_attachment(db: AsyncSession, attachment_id: str, branch_id: str) -> ChatAttachment:
    row = (await db.execute(text(SELECT_METADATA), {"id": attachment_id})).mappings().one_or_none()
    if row is None or row["branch_id"] != branch_id:
        raise HTTPException(422, "Вложение отсутствует или относится к другому участку")
    return ChatAttachment(
        id=row["id"], name=row["name"], size=row["size"], mime_type=row["mime_type"],
        category=row["category"], preview_url=f"/api/v1/files/{row['id']}",
    )

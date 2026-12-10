"""Validating and storing uploads; streaming them back only to permitted users."""
import hashlib

from fastapi import HTTPException, UploadFile, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.models import StoredFile, User

IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/heic", "image/heif"}
PDF_TYPES = {"application/pdf"}

# Check the real file signature, not just the client-supplied content type.
_MAGIC = {
    "image/jpeg": [b"\xff\xd8\xff"],
    "image/png": [b"\x89PNG\r\n\x1a\n"],
    "image/webp": [b"RIFF"],
    "application/pdf": [b"%PDF-"],
}


def _looks_like(content_type: str, data: bytes) -> bool:
    if content_type in ("image/heic", "image/heif"):
        return data[4:12] in (b"ftypheic", b"ftypheix", b"ftypmif1", b"ftypmsf1", b"ftyphevc")
    return any(data.startswith(sig) for sig in _MAGIC.get(content_type, []))


async def save_upload(db: Session, upload: UploadFile, owner: User, allowed: set[str], max_bytes: int) -> StoredFile:
    content_type = (upload.content_type or "").lower()
    if content_type not in allowed:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Unsupported file type. Allowed: {', '.join(sorted(allowed))}")
    data = await upload.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"File is larger than {max_bytes // (1024 * 1024)} MB")
    if not data:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The file is empty")
    if not _looks_like(content_type, data):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The file content does not match its type")
    safe_name = "".join(c for c in (upload.filename or "file") if c.isalnum() or c in "._- ")[:200] or "file"
    stored = StoredFile(owner_id=owner.id, filename=safe_name, content_type=content_type,
                        size_bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), data=data)
    db.add(stored)
    db.flush()
    return stored


def file_response(stored: StoredFile, inline: bool = True) -> Response:
    disposition = "inline" if inline else "attachment"
    return Response(
        content=stored.data, media_type=stored.content_type,
        headers={
            "Content-Disposition": f'{disposition}; filename="{stored.filename}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )

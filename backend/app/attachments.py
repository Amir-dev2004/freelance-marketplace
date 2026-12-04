"""منطق مشترک فایل‌های ضمیمه (عکس، PDF یا ZIP) برای رزومه و گواهینامه."""

from collections import defaultdict
from urllib.parse import unquote

from fastapi import HTTPException, Request
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.file_types import ATTACHMENT_EXTENSIONS, safe_display_name
from app.uploads import delete_file, read_upload_body, save_file, validate_upload


def files_by_owner(db: Session, file_model, owner_field: str, owner_ids: list[int]) -> dict:
    grouped = defaultdict(list)
    if not owner_ids:
        return grouped
    owner_column = getattr(file_model, owner_field)
    rows = (
        db.query(file_model)
        .filter(owner_column.in_(owner_ids))
        .order_by(file_model.id)
        .all()
    )
    for file in rows:
        grouped[getattr(file, owner_field)].append(file)
    return grouped


def files_payload(files: list, kind: str) -> list[dict]:
    return [
        {
            "id": file.id,
            "name": file.original_name,
            "type": file.mime_type,
            "size": file.size_bytes,
            "url": f"/files/{kind}/{file.id}",
        }
        for file in files
    ]


async def add_attachment(
    request: Request, db: Session, *, file_model, owner_field: str, owner_id: int, subdir: str
):
    """بدنهٔ درخواست خودِ فایل است؛ نوع واقعی فایل از محتوا تشخیص داده می‌شود."""
    owner_column = getattr(file_model, owner_field)
    current = db.query(func.count(file_model.id)).filter(owner_column == owner_id).scalar()
    if current >= settings.MAX_FILES_PER_DOCUMENT:
        raise HTTPException(
            status_code=400,
            detail=f"حداکثر {settings.MAX_FILES_PER_DOCUMENT} فایل می‌توانی اضافه کنی.",
        )

    data = await read_upload_body(request, allow_archive=True)
    extension, mime = validate_upload(data, ATTACHMENT_EXTENSIONS)

    display_name = safe_display_name(unquote(request.headers.get("x-file-name", "")), extension)
    stored_name = save_file(subdir, data, extension)

    try:
        row = file_model(
            **{owner_field: owner_id},
            stored_name=stored_name,
            original_name=display_name,
            mime_type=mime,
            size_bytes=len(data),
        )
        db.add(row)
        db.commit()
    except Exception:
        db.rollback()
        delete_file(subdir, stored_name)  # فایل بدون رکورد باقی نماند
        raise

    return row


def remove_attachment(
    db: Session, *, file_model, owner_field: str, owner_id: int, file_id: int, subdir: str
) -> None:
    owner_column = getattr(file_model, owner_field)
    row = db.query(file_model).filter(file_model.id == file_id, owner_column == owner_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="فایل پیدا نشد.")

    stored_name = row.stored_name
    db.delete(row)
    db.commit()
    delete_file(subdir, stored_name)

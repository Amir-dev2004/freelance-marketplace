from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse

from app.config import settings
from app.file_types import STORED_NAME_PATTERN, detect_file_type, inspect_zip, new_stored_name

TYPE_ERROR = "فقط فایل‌های JPG، PNG{extra} مجاز است."


def max_upload_bytes() -> int:
    return int(settings.MAX_UPLOAD_MB * 1024 * 1024)


def max_archive_bytes() -> int:
    return int(settings.MAX_ARCHIVE_MB * 1024 * 1024)


async def read_upload_body(
    request: Request, allow_archive: bool = False, limit_bytes: int | None = None
) -> bytes:
    """بدنهٔ درخواست (خود فایل) را با رعایت سقف حجم می‌خواند.

    سقف دقیق هر نوع فایل بعد از تشخیص نوع در validate_upload اعمال می‌شود؛ اینجا فقط
    بزرگ‌ترین سقف ممکن برای جلوگیری از پر شدن حافظه اعمال می‌شود.
    """
    limit = max(max_upload_bytes(), max_archive_bytes()) if allow_archive else max_upload_bytes()
    detail = f"حجم فایل بیش از حد مجاز است (عکس و PDF حداکثر {settings.MAX_UPLOAD_MB:g} و ZIP حداکثر {settings.MAX_ARCHIVE_MB:g} مگابایت)."
    if limit_bytes is not None:  # سقف اختصاصی (مثلاً عکس پروفایل)
        limit = limit_bytes
        detail = f"حجم فایل نباید بیشتر از {limit_bytes / (1024 * 1024):g} مگابایت باشد."
    too_large = HTTPException(status_code=413, detail=detail)

    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise too_large

    chunks, total = [], 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > limit:
            raise too_large
        chunks.append(chunk)

    data = b"".join(chunks)
    if not data:
        raise HTTPException(status_code=400, detail="فایلی ارسال نشد.")
    return data


def validate_upload(data: bytes, allowed_extensions: set[str]) -> tuple[str, str]:
    """نوع واقعی فایل را از محتوا تشخیص می‌دهد و فقط فرمت‌های مجاز را می‌پذیرد."""
    detected = detect_file_type(data)
    if detected is None or detected[0] not in allowed_extensions:
        extra = "".join(
            f"، {label}" for key, label in (("pdf", "PDF"), ("zip", "ZIP")) if key in allowed_extensions
        )
        raise HTTPException(status_code=400, detail=TYPE_ERROR.format(extra=extra))

    extension = detected[0]
    if extension == "zip":
        if len(data) > max_archive_bytes():
            raise HTTPException(
                status_code=413,
                detail=f"حجم فایل ZIP نباید بیشتر از {settings.MAX_ARCHIVE_MB:g} مگابایت باشد.",
            )
        problem = inspect_zip(data)
        if problem:
            raise HTTPException(status_code=400, detail=problem)
    elif len(data) > max_upload_bytes():
        raise HTTPException(
            status_code=413,
            detail=f"حجم فایل نباید بیشتر از {settings.MAX_UPLOAD_MB:g} مگابایت باشد.",
        )

    return detected


def _resolve(subdir: str, stored_name: str) -> Path:
    if not STORED_NAME_PATTERN.fullmatch(stored_name):
        raise HTTPException(status_code=404, detail="فایل پیدا نشد.")

    base = (settings.UPLOAD_DIR / subdir).resolve()
    path = (base / stored_name).resolve()
    if base not in path.parents:
        raise HTTPException(status_code=404, detail="فایل پیدا نشد.")
    return path


def save_file(subdir: str, data: bytes, extension: str) -> str:
    """فایل را با نام تصادفی ذخیره می‌کند و نام ذخیره‌شده را برمی‌گرداند."""
    stored_name = new_stored_name(extension)
    path = _resolve(subdir, stored_name)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "xb") as handle:
        handle.write(data)
    return stored_name


def delete_file(subdir: str, stored_name: str | None) -> None:
    if not stored_name:
        return
    try:
        _resolve(subdir, stored_name).unlink(missing_ok=True)
    except (HTTPException, OSError):
        pass  # حذف فایل نباید باعث خطای درخواست شود


def file_response(
    subdir: str, stored_name: str, mime_type: str, display_name: str, download: bool
) -> FileResponse:
    path = _resolve(subdir, stored_name)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="فایل پیدا نشد.")

    return FileResponse(
        path,
        media_type=mime_type,
        filename=display_name,
        # فایل ZIP همیشه به‌صورت دانلود ارائه می‌شود
        content_disposition_type="attachment" if (download or mime_type == "application/zip") else "inline",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, max-age=3600",
        },
    )

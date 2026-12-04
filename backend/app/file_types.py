"""توابع خالص (بدون وابستگی) برای تشخیص نوع واقعی فایل و ساخت نام امن."""

import io
import os
import re
import secrets
import zipfile

# (پسوند، MIME، امضای ابتدای فایل)؛ نوع فایل از محتوا تشخیص داده می‌شود، نه پسوند
SIGNATURES = (
    ("jpg", "image/jpeg", b"\xff\xd8\xff"),
    ("png", "image/png", b"\x89PNG\r\n\x1a\n"),
    ("pdf", "application/pdf", b"%PDF-"),
    ("zip", "application/zip", b"PK\x03\x04"),
)

IMAGE_EXTENSIONS = {"jpg", "png"}
DOCUMENT_EXTENSIONS = {"jpg", "png", "pdf"}
ATTACHMENT_EXTENSIONS = {"jpg", "png", "pdf", "zip"}

# پسوندهای اجرایی و خطرناک که داخل ZIP مجاز نیستند
DANGEROUS_EXTENSIONS = {
    ".exe", ".bat", ".cmd", ".com", ".msi", ".scr", ".pif", ".js", ".jse", ".vbs", ".vbe",
    ".wsf", ".ps1", ".sh", ".jar", ".dll", ".lnk", ".hta", ".reg", ".apk", ".php",
}
MAX_ZIP_ENTRIES = 200
MAX_ZIP_UNCOMPRESSED_BYTES = 200 * 1024 * 1024

STORED_NAME_PATTERN = re.compile(r"^[0-9a-f]{32}\.(jpg|png|pdf|zip)$")


def detect_file_type(data: bytes) -> tuple[str, str] | None:
    """(پسوند، MIME) را از روی بایت‌های ابتدای فایل برمی‌گرداند؛ در غیر این صورت None."""
    for extension, mime, signature in SIGNATURES:
        if data.startswith(signature):
            return extension, mime
    return None


def new_stored_name(extension: str) -> str:
    """نام تصادفی و غیرقابل‌پیش‌بینی برای ذخیره روی دیسک."""
    return f"{secrets.token_hex(16)}.{extension}"


def safe_display_name(original: str | None, extension: str) -> str:
    """نام اصلی فایل را فقط برای نمایش/دانلود پاک‌سازی می‌کند (هرگز برای مسیر دیسک استفاده نمی‌شود)."""
    name = os.path.basename((original or "").replace("\\", "/"))
    name = re.sub(r"[\x00-\x1f\x7f\"'<>:*?|]", "", name).strip(" .")
    stem = os.path.splitext(name)[0].strip(" .")[:100] or "file"
    return f"{stem}.{extension}"


def inspect_zip(data: bytes) -> str | None:
    """فایل ZIP را (بدون استخراج) بررسی می‌کند؛ در صورت مشکل پیام خطا را برمی‌گرداند."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()

            if not entries:
                return "فایل ZIP خالی است."
            if len(entries) > MAX_ZIP_ENTRIES:
                return f"فایل ZIP بیشتر از {MAX_ZIP_ENTRIES} فایل دارد."
            if sum(entry.file_size for entry in entries) > MAX_ZIP_UNCOMPRESSED_BYTES:
                return "حجم محتوای فایل ZIP بعد از باز شدن بیش از حد مجاز است."

            for entry in entries:
                name = entry.filename.replace("\\", "/")
                if name.startswith("/") or ".." in name.split("/") or re.match(r"^[A-Za-z]:", name):
                    return "مسیر فایل‌های داخل ZIP نامعتبر است."
                if os.path.splitext(name)[1].lower() in DANGEROUS_EXTENSIONS:
                    return "فایل ZIP شامل فایل اجرایی یا خطرناک است و پذیرفته نمی‌شود."
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, ValueError):
        return "فایل ZIP معتبر نیست."

    return None

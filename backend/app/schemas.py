import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

MAX_INT = 2_000_000_000  # سقف نوع int دیتابیس

EMAIL_PATTERN = re.compile(
    r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$"
)
PERSIAN_ARABIC_PATTERN = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")


def _clean_text(value: str | None) -> str | None:
    """متن را trim می‌کند؛ رشتهٔ خالی را None برمی‌گرداند."""
    if value is None:
        return None
    value = value.strip()
    return value or None


def _validate_unique_ids(value: list[int], label: str) -> list[int]:
    if any(item <= 0 for item in value):
        raise ValueError(f"شناسهٔ {label} نامعتبر است.")
    if len(value) != len(set(value)):
        raise ValueError(f"{label} تکراری مجاز نیست.")
    return value


def validate_password_rules(value: str) -> str:
    if len(value) < 8 or not re.search(r"[A-Za-z]", value):
        raise ValueError("رمز عبور باید حداقل ۸ کاراکتر و شامل حداقل یک حرف انگلیسی باشد.")
    if PERSIAN_ARABIC_PATTERN.search(value):
        raise ValueError("رمز عبور نباید شامل حروف فارسی یا عربی باشد.")
    return value


# ---------- احراز هویت ----------

class LoginRequest(BaseModel):
    email: str = Field(max_length=100)
    password: str = Field(max_length=128)


class SignupRequest(BaseModel):
    name: str = Field(min_length=2, max_length=50)
    phone: str | None = None
    address: str = Field(min_length=2, max_length=250)
    email: str = Field(max_length=100)
    codemeli: str
    password: str = Field(max_length=128)
    confirm_password: str = Field(max_length=128)

    @field_validator("name", "address")
    @classmethod
    def validate_required_text(cls, value):
        value = value.strip()
        if len(value) < 2:
            raise ValueError("این فیلد نمی‌تواند خالی یا خیلی کوتاه باشد.")
        return value

    @field_validator("email")
    @classmethod
    def validate_email(cls, value):
        value = value.strip().lower()
        if not EMAIL_PATTERN.fullmatch(value):
            raise ValueError("ایمیل معتبر نیست.")
        return value

    @field_validator("codemeli")
    @classmethod
    def validate_codemeli(cls, value):
        value = value.strip()
        if not re.fullmatch(r"\d{10}", value):
            raise ValueError("کد ملی باید ۱۰ رقم باشد.")
        return value

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value):
        value = _clean_text(value)
        if value and not re.fullmatch(r"09\d{9}", value):
            raise ValueError("شماره موبایل معتبر نیست (مثال: 09123456789).")
        return value

    @field_validator("password")
    @classmethod
    def validate_password(cls, value):
        return validate_password_rules(value)

    @model_validator(mode="after")
    def passwords_match(self):
        if self.password != self.confirm_password:
            raise ValueError("رمز عبور و تکرار آن یکسان نیستند.")
        return self


class ForgotPasswordRequest(BaseModel):
    email: str = Field(max_length=100)


class ResetPasswordRequest(BaseModel):
    token: str = Field(max_length=200)
    new_password: str = Field(max_length=128)
    confirm_password: str = Field(max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, value):
        return validate_password_rules(value)

    @model_validator(mode="after")
    def passwords_match(self):
        if self.new_password != self.confirm_password:
            raise ValueError("رمز عبور و تکرار آن یکسان نیستند.")
        return self


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(max_length=128)
    confirm_password: str = Field(max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, value):
        return validate_password_rules(value)

    @model_validator(mode="after")
    def check_passwords(self):
        if self.new_password != self.confirm_password:
            raise ValueError("رمز عبور جدید و تکرار آن یکسان نیستند.")
        if self.new_password == self.current_password:
            raise ValueError("رمز عبور جدید باید با رمز فعلی متفاوت باشد.")
        return self


# ---------- پروژه ----------

class ProjectSaveRequest(BaseModel):
    """ایجاد و ویرایش پروژه (Draft یا انتشار با وضعیت Open)."""

    title: str = Field(min_length=1, max_length=50)
    description: str = Field(min_length=1, max_length=5000)
    pricing_type: Literal["Fixed Price", "Hourly"]
    budget: int = Field(gt=0, le=MAX_INT)
    deadline: date | None = None
    estimated_hours: int | None = Field(default=None, gt=0, le=100_000)
    status: Literal["Draft", "Open"] = "Draft"
    category_ids: list[int] = Field(default_factory=list, max_length=20)
    skill_ids: list[int] = Field(default_factory=list, max_length=30)

    @field_validator("title", "description")
    @classmethod
    def validate_text(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("این فیلد نمی‌تواند خالی باشد.")
        return value

    @field_validator("deadline")
    @classmethod
    def validate_deadline(cls, value):
        if value is not None and value < date.today():
            raise ValueError("مهلت انجام نمی‌تواند در گذشته باشد.")
        return value

    @field_validator("category_ids")
    @classmethod
    def validate_category_ids(cls, value):
        return _validate_unique_ids(value, "دسته‌بندی")

    @field_validator("skill_ids")
    @classmethod
    def validate_skill_ids(cls, value):
        return _validate_unique_ids(value, "مهارت")

    @model_validator(mode="after")
    def published_project_must_be_complete(self):
        if self.status == "Open" and not (self.category_ids and self.skill_ids):
            raise ValueError(
                "برای انتشار پروژه، حداقل یک دسته‌بندی و یک مهارت انتخاب کن."
            )
        return self


# ---------- پیشنهاد ----------

class ProposalCreateRequest(BaseModel):
    cover_letter: str = Field(min_length=1, max_length=5000)
    budget: int = Field(gt=0, le=MAX_INT)
    estimated_duration_days: int = Field(gt=0, le=3650)
    estimated_hours: int | None = Field(default=None, gt=0, le=100_000)

    @field_validator("cover_letter")
    @classmethod
    def validate_cover_letter(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("متن پیشنهاد نمی‌تواند خالی باشد.")
        return value


# ---------- پروفایل ----------

class ProfileUpdateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=50)
    professional_title: str | None = Field(default=None, max_length=100)
    bio: str | None = Field(default=None, max_length=1000)
    location: str | None = Field(default=None, max_length=150)
    skill_ids: list[int] = Field(default_factory=list, max_length=30)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value):
        value = value.strip()
        if len(value) < 2:
            raise ValueError("نام نمی‌تواند خالی یا خیلی کوتاه باشد.")
        return value

    @field_validator("professional_title", "bio", "location")
    @classmethod
    def validate_optional_text(cls, value):
        return _clean_text(value)

    @field_validator("skill_ids")
    @classmethod
    def validate_skill_ids(cls, value):
        return _validate_unique_ids(value, "مهارت")


# ---------- نمونه‌کار و گواهینامه ----------

def _validate_http_url(value: str | None) -> str | None:
    value = _clean_text(value)
    if value is None:
        return None
    if not re.fullmatch(r"https?://\S+", value, re.IGNORECASE):
        raise ValueError("لینک باید با http:// یا https:// شروع شود.")
    return value


class PortfolioRequest(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=1000)
    url: str | None = Field(default=None, max_length=500)
    is_public: bool = True

    @field_validator("title")
    @classmethod
    def validate_title(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("عنوان نمونه‌کار نمی‌تواند خالی باشد.")
        return value

    @field_validator("description")
    @classmethod
    def validate_description(cls, value):
        return _clean_text(value)

    @field_validator("url")
    @classmethod
    def validate_url(cls, value):
        return _validate_http_url(value)


class CertificateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    issuer: str | None = Field(default=None, max_length=150)
    issue_date: date | None = None
    expiry_date: date | None = None
    description: str | None = Field(default=None, max_length=4000)
    is_public: bool = True

    @field_validator("title")
    @classmethod
    def validate_title(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("عنوان گواهینامه نمی‌تواند خالی باشد.")
        return value

    @field_validator("issuer", "description")
    @classmethod
    def validate_optional_text(cls, value):
        return _clean_text(value)

    @field_validator("issue_date")
    @classmethod
    def validate_issue_date(cls, value):
        if value is not None and value > date.today():
            raise ValueError("تاریخ دریافت نمی‌تواند در آینده باشد.")
        return value

    @model_validator(mode="after")
    def check_dates(self):
        if self.issue_date and self.expiry_date and self.expiry_date < self.issue_date:
            raise ValueError("تاریخ انقضا نمی‌تواند قبل از تاریخ دریافت باشد.")
        return self


class ResumeRequest(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    content: str | None = Field(default=None, max_length=10000)
    is_public: bool = True

    @field_validator("title")
    @classmethod
    def validate_title(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("عنوان رزومه نمی‌تواند خالی باشد.")
        return value

    @field_validator("content")
    @classmethod
    def validate_content(cls, value):
        return _clean_text(value)


class CatalogNameRequest(BaseModel):
    """نام دسته‌بندی یا مهارت (مدیریت توسط Admin)."""

    name: str = Field(min_length=1, max_length=100)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value):
        value = " ".join(value.split())
        if not value:
            raise ValueError("نام نمی‌تواند خالی باشد.")
        return value


# ---------- فضای کاری: پیام، تحویل، نظر ----------

class MessageRequest(BaseModel):
    body: str = Field(min_length=1, max_length=2000)

    @field_validator("body")
    @classmethod
    def validate_body(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("متن پیام نمی‌تواند خالی باشد.")
        return value


class DeliveryRequest(BaseModel):
    description: str | None = Field(default=None, max_length=4000)
    link_url: str | None = Field(default=None, max_length=500)

    @field_validator("description")
    @classmethod
    def validate_description(cls, value):
        return _clean_text(value)

    @field_validator("link_url")
    @classmethod
    def validate_link(cls, value):
        return _validate_http_url(value)


class RevisionRequest(BaseModel):
    note: str = Field(min_length=1, max_length=2000)

    @field_validator("note")
    @classmethod
    def validate_note(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("توضیح درخواست اصلاح را بنویس.")
        return value


class ReviewRequest(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=1000)

    @field_validator("comment")
    @classmethod
    def validate_comment(cls, value):
        return _clean_text(value)


# Backward-compatible names used by the project router.
# Create and update currently share the same validated payload structure.
ProjectCreateRequest = ProjectSaveRequest
ProjectUpdateRequest = ProjectSaveRequest

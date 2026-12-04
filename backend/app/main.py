import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.sessions import SessionMiddleware

from app.admin import router as admin_router
from app.auth import router as auth_router
from app.catalog import router as catalog_router
from app.certificates import router as certificates_router
from app.config import settings
from app.deliveries import router as deliveries_router
from app.messages import router as messages_router
from app.notifications import router as notifications_router
from app.portfolio import router as portfolio_router
from app.profile import router as profile_router
from app.projects import router as projects_router
from app.proposals import router as proposals_router
from app.resumes import router as resumes_router
from app.reviews import router as reviews_router
from app.saved import router as saved_router
from app.workspace import router as workspace_router

logger = logging.getLogger("uvicorn.error")

app = FastAPI(title="Freelancer Marketplace API")

app.add_middleware(
    SessionMiddleware,
    secret_key=settings.SECRET_KEY,
    session_cookie=settings.SESSION_COOKIE,
    max_age=settings.SESSION_EXPIRE_HOURS * 60 * 60,
    same_site="lax",
    https_only=False,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.FRONTEND_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(catalog_router)
app.include_router(projects_router)
app.include_router(proposals_router)
app.include_router(profile_router)
app.include_router(saved_router)
app.include_router(portfolio_router)
app.include_router(certificates_router)
app.include_router(resumes_router)
app.include_router(workspace_router)
app.include_router(messages_router)
app.include_router(deliveries_router)
app.include_router(reviews_router)
app.include_router(notifications_router)
app.include_router(admin_router)


# ---------- پیام‌های خطای اعتبارسنجی به فارسی ----------

FIELD_LABELS = {
    "email": "ایمیل",
    "password": "رمز عبور",
    "confirm_password": "تکرار رمز عبور",
    "new_password": "رمز عبور جدید",
    "name": "نام و نام خانوادگی",
    "phone": "شماره موبایل",
    "address": "آدرس",
    "codemeli": "کد ملی",
    "title": "عنوان پروژه",
    "description": "توضیحات",
    "pricing_type": "نوع قیمت‌گذاری",
    "budget": "مبلغ",
    "deadline": "مهلت انجام",
    "status": "وضعیت",
    "category_ids": "دسته‌بندی‌ها",
    "skill_ids": "مهارت‌ها",
    "cover_letter": "متن پیشنهاد",
    "estimated_duration_days": "زمان تخمینی (روز)",
    "estimated_hours": "ساعات تخمینی",
    "professional_title": "عنوان حرفه‌ای",
    "bio": "معرفی کوتاه",
    "location": "محل سکونت",
    "token": "لینک بازیابی",
    "current_password": "رمز عبور فعلی",
    "min_budget": "حداقل بودجه",
    "max_budget": "حداکثر بودجه",
    "min_hours": "حداقل ساعات",
    "max_hours": "حداکثر ساعات",
    "max_delivery_days": "زمان تحویل",
    "sort": "مرتب‌سازی",
    "issuer": "صادرکننده",
    "issue_date": "تاریخ دریافت",
    "expiry_date": "تاریخ انقضا",
    "url": "لینک",
    "content": "متن",
    "body": "متن پیام",
    "note": "توضیح اصلاح",
    "rating": "امتیاز",
    "link_url": "لینک",
    "q": "عبارت جست‌وجو",
}


def _validation_message(error: dict) -> str:
    error_type = error.get("type", "")
    context = error.get("ctx") or {}
    location = [part for part in error.get("loc", ()) if isinstance(part, str)]
    field = next((part for part in reversed(location) if part in FIELD_LABELS), None)
    label = FIELD_LABELS.get(field, "ورودی")

    if error_type == "value_error":
        # پیام‌هایی که خودمان در validatorها نوشته‌ایم
        return str(error.get("msg", "")).removeprefix("Value error, ")
    if error_type == "missing":
        return f"فیلد «{label}» الزامی است."
    if error_type in ("string_too_short", "too_short"):
        return f"فیلد «{label}» کوتاه‌تر از حد مجاز است."
    if error_type in ("string_too_long", "too_long"):
        return f"فیلد «{label}» بلندتر از حد مجاز است."
    if error_type == "greater_than":
        return f"مقدار «{label}» باید بیشتر از صفر باشد."
    if error_type == "greater_than_equal":
        return f"مقدار «{label}» نمی‌تواند منفی باشد."
    if error_type in ("less_than", "less_than_equal"):
        return f"مقدار «{label}» بزرگ‌تر از حد مجاز است."
    if error_type == "json_invalid":
        return "درخواست نامعتبر است."

    return f"مقدار «{label}» معتبر نیست."


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    messages = [_validation_message(error) for error in exc.errors()]
    return JSONResponse(
        status_code=422,
        content={"detail": " ".join(dict.fromkeys(filter(None, messages)))},
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    """خطای پیش‌بینی‌نشده: جزئیات در ترمینال ثبت می‌شود و فرانت‌اند پیام قابل‌فهم می‌گیرد.

    پاسخ‌های ۵۰۰ از میان CORSMiddleware رد نمی‌شوند؛ بدون این هدرها مرورگر پاسخ را نمی‌بیند
    و فقط «ارتباط با سرور برقرار نشد» نشان می‌دهد.
    """
    logger.error("Unhandled error on %s %s", request.method, request.url.path, exc_info=exc)

    headers = {}
    origin = request.headers.get("origin")
    if origin in settings.FRONTEND_ORIGINS:
        headers = {
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Credentials": "true",
            "Vary": "Origin",
        }
    return JSONResponse(
        status_code=500,
        content={"detail": "خطای داخلی سرور رخ داد. جزئیات در ترمینال Backend ثبت شده است."},
        headers=headers,
    )


@app.get("/")
def root():
    return {"message": "Freelancer Marketplace API is running"}

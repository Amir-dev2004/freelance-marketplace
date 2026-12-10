from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user, get_roles, inactive_message, is_admin
from app.avatars import avatar_url
from app.models import PasswordResetToken, User, UserProfile, UserRole
from app.rate_limit import RateLimiter
from app.schemas import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    ResetPasswordRequest,
    SignupRequest,
)
from app.sessions import (
    clear_cookie,
    create_session,
    current_session,
    revoke_session,
    revoke_user_sessions,
)
from app.security import (
    generate_reset_token,
    hash_password,
    hash_reset_token,
    utcnow,
    verify_dummy_password,
    verify_password,
)

router = APIRouter(tags=["Auth"])

# Rate Limiting (سمت Backend)
login_limiter = RateLimiter(*settings.LOGIN_RATE_LIMIT)
forgot_password_limiter = RateLimiter(*settings.FORGOT_PASSWORD_RATE_LIMIT)
change_password_limiter = RateLimiter(*settings.CHANGE_PASSWORD_RATE_LIMIT)

# هر کاربر عادی هم کارفرماست و هم فریلنسر
DEFAULT_ROLES = ("Client", "Freelancer")


def _user_payload(db: Session, user: User) -> dict:
    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    return {
        "avatar_url": avatar_url(user.id, profile),
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "roles": get_roles(db, user.id),
        "is_admin": is_admin(db, user.id),
    }


@router.post("/login")
def login(
    data: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)
):
    # اگر IP بیش از حد تلاش ناموفق داشته باشد، همین‌جا 429 برمی‌گردد
    login_limiter.check(request)

    email = data.email.strip().lower()
    user = db.query(User).filter(func.lower(User.email) == email).first()

    # پیام یکسان: مشخص نمی‌کنیم ایمیل اشتباه بوده یا رمز عبور
    if user is None:
        verify_dummy_password(data.password)
    if user is None or not verify_password(data.password, user.password_hash):
        login_limiter.hit(request)
        raise HTTPException(status_code=401, detail="ایمیل یا رمز عبور نادرست است.")

    if user.account_status.lower() != "active":
        raise HTTPException(status_code=403, detail=inactive_message(user))

    # اگر همین تب قبلاً وارد شده بود، نشست قبلی باطل می‌شود (جلوگیری از Session Fixation)؛
    # نشست تب‌های دیگر (حتی کاربر دیگر) دست‌نخورده می‌ماند.
    previous = current_session(db, request)
    if previous is not None:
        revoke_session(db, previous)

    create_session(db, request, response, user.id)

    return {"message": "ورود با موفقیت انجام شد.", "user": _user_payload(db, user)}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    """فقط نشست همین تب باطل می‌شود؛ تب‌ها و کاربران دیگر وارد می‌مانند."""
    session = current_session(db, request)
    if session is not None:
        revoke_session(db, session)
    clear_cookie(request, response)
    return {"message": "از حساب کاربری خارج شدی."}


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _user_payload(db, user)


@router.post("/signup", status_code=201)
def signup(data: SignupRequest, db: Session = Depends(get_db)):
    duplicate = (func.lower(User.email) == data.email) | (User.codemeli == data.codemeli)
    if data.phone:
        duplicate = duplicate | (User.phone == data.phone)

    if db.query(User.id).filter(duplicate).first():
        raise HTTPException(
            status_code=409, detail="حسابی با این مشخصات از قبل وجود دارد."
        )

    new_user = User(
        name=data.name,
        phone=data.phone,
        address=data.address,
        email=data.email,
        codemeli=data.codemeli,
        password_hash=hash_password(data.password),
    )

    try:
        db.add(new_user)
        db.flush()

        for role in DEFAULT_ROLES:
            db.add(UserRole(user_id=new_user.id, role=role))

        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="حسابی با این مشخصات از قبل وجود دارد."
        )

    return {"message": "ثبت‌نام با موفقیت انجام شد."}


@router.post("/forgot-password")
def forgot_password(
    data: ForgotPasswordRequest, request: Request, db: Session = Depends(get_db)
):
    forgot_password_limiter.check(request)
    forgot_password_limiter.hit(request)

    # پیام یکسان برای جلوگیری از افشای وجود یا عدم وجود ایمیل
    response = {
        "message": "اگر این ایمیل در سایت ثبت شده باشد، لینک بازیابی رمز عبور ساخته می‌شود."
    }

    email = data.email.strip().lower()
    user = db.query(User).filter(func.lower(User.email) == email).first()

    if user is None:
        return response

    now = utcnow()

    # لینک‌های قبلیِ استفاده‌نشده باطل می‌شوند
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.used_at.is_(None),
    ).update({PasswordResetToken.used_at: now}, synchronize_session=False)

    token = generate_reset_token()

    # فقط هش توکن ذخیره می‌شود؛ لینک زمان‌دار و یک‌بارمصرف است
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_reset_token(token),
            expires_at=now + timedelta(minutes=settings.PASSWORD_RESET_MINUTES),
        )
    )
    db.commit()

    # در محیط توسعه ایمیل ارسال نمی‌شود؛ لینک در ترمینال چاپ می‌شود
    print(f"Password reset link: {settings.FRONTEND_URL}/reset-password.html?token={token}")

    return response


@router.post("/reset-password")
def reset_password(data: ResetPasswordRequest, db: Session = Depends(get_db)):
    now = utcnow()

    reset_record = (
        db.query(PasswordResetToken)
        .filter(
            PasswordResetToken.token_hash == hash_reset_token(data.token),
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.expires_at > now,
        )
        .first()
    )

    user = (
        db.query(User).filter(User.id == reset_record.user_id).first()
        if reset_record
        else None
    )

    if user is None:
        raise HTTPException(
            status_code=400, detail="لینک بازیابی نامعتبر است یا منقضی شده است."
        )

    user.password_hash = hash_password(data.new_password)

    # لینک یک‌بارمصرف است
    reset_record.used_at = now

    # با تغییر رمز، همهٔ نشست‌های قبلی این کاربر باطل می‌شود
    revoke_user_sessions(db, user.id)

    db.commit()

    return {"message": "رمز عبور با موفقیت تغییر کرد."}


@router.post("/change-password")
def change_password(
    data: ChangePasswordRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """تغییر رمز عبور حساب کاربرِ واردشده (فقط حساب خودش، با تأیید رمز فعلی)."""
    limiter_key = f"change-password:{user.id}"
    change_password_limiter.check(request, key=limiter_key)

    # کد 400 (نه 401) تا فرانت‌اند کاربر را به صفحهٔ ورود نفرستد
    if not verify_password(data.current_password, user.password_hash):
        change_password_limiter.hit(request, key=limiter_key)
        raise HTTPException(status_code=400, detail="رمز عبور فعلی نادرست است.")

    user.password_hash = hash_password(data.new_password)

    # بقیهٔ نشست‌های این حساب (تب‌ها و دستگاه‌های دیگر) باطل می‌شوند؛ نشست فعلی می‌ماند
    revoke_user_sessions(db, user.id, except_session_id=getattr(request.state, "session_id", None))

    # لینک‌های بازیابیِ استفاده‌نشده بعد از تغییر رمز باطل می‌شوند
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.used_at.is_(None),
    ).update({PasswordResetToken.used_at: utcnow()}, synchronize_session=False)

    db.commit()

    return {"message": "رمز عبور با موفقیت تغییر کرد."}

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, false, func
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies import require_regular_user
from app.models import Message, Notification, User
from app.notifications import notify
from app.rate_limit import RateLimiter
from app.schemas import MessageRequest
from app.workspace import get_participation

router = APIRouter(tags=["Messages"])

# محدودیت ارسال پیام (جلوگیری از سیل پیام)
message_limiter = RateLimiter(*settings.MESSAGE_RATE_LIMIT)


def _payload(message: Message, sender_name: str, my_id: int) -> dict:
    return {
        "id": message.id,
        "body": message.body,
        "created_at": message.created_at,
        "read_at": message.read_at,
        "sender": {"id": message.sender_id, "name": sender_name},
        "is_mine": message.sender_id == my_id,
    }


def _unread_count(db: Session, project_id: int, user_id: int) -> int:
    return (
        db.query(func.count(Message.id))
        .filter(
            Message.project_id == project_id,
            Message.sender_id != user_id,
            Message.read_at.is_(None),
        )
        .scalar()
    )


@router.get("/projects/{project_id}/messages")
def list_messages(
    project_id: int,
    after_id: int | None = Query(default=None, ge=0),
    before_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=50, ge=1, le=100),
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    """تاریخچهٔ گفتگو. بدون پارامتر: آخرین پیام‌ها؛ after_id: پیام‌های جدیدتر؛ before_id: قدیمی‌تر."""
    get_participation(db, project_id, user)

    base = (
        db.query(Message, User.name)
        .join(User, User.id == Message.sender_id)
        .filter(Message.project_id == project_id)
    )

    has_more = False
    if after_id is not None:
        rows = base.filter(Message.id > after_id).order_by(Message.id.asc()).limit(limit).all()
    else:
        if before_id is not None:
            base = base.filter(Message.id < before_id)
        rows = base.order_by(desc(Message.id)).limit(limit + 1).all()
        has_more = len(rows) > limit
        rows = list(reversed(rows[:limit]))

    return {
        "items": [_payload(message, name, user.id) for message, name in rows],
        "has_more": has_more,
        "unread_count": _unread_count(db, project_id, user.id),
    }


@router.post("/projects/{project_id}/messages", status_code=201)
def send_message(
    project_id: int,
    data: MessageRequest,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    part = get_participation(db, project_id, user)

    if part.project.project_status == "Cancelled":
        raise HTTPException(status_code=400, detail="پروژه لغو شده است و پیام جدید پذیرفته نمی‌شود.")

    limiter_key = f"message:{user.id}"
    message_limiter.check(request=None, key=limiter_key)
    message_limiter.hit(request=None, key=limiter_key)

    message = Message(project_id=project_id, sender_id=user.id, body=data.body)
    db.add(message)

    other = part.freelancer if part.role == "client" else part.client
    notify(
        db, other.id, "message", f"پیام جدید در پروژهٔ «{part.project.title}»",
        f"workspace.html?id={project_id}", dedupe=True,
    )
    db.commit()

    return {"message": "پیام ارسال شد.", "item": _payload(message, user.name, user.id)}


@router.post("/projects/{project_id}/messages/read")
def mark_messages_read(
    project_id: int, user: User = Depends(require_regular_user), db: Session = Depends(get_db)
):
    """پیام‌های دریافتی را خوانده‌شده می‌کند (پیام‌های خودِ کاربر تغییری نمی‌کنند)."""
    get_participation(db, project_id, user)

    db.query(Message).filter(
        Message.project_id == project_id,
        Message.sender_id != user.id,
        Message.read_at.is_(None),
    ).update({Message.read_at: func.sysdatetime()}, synchronize_session=False)

    # اعلان «پیام جدید» همین پروژه هم خوانده می‌شود
    db.query(Notification).filter(
        Notification.user_id == user.id,
        Notification.type == "message",
        Notification.link == f"workspace.html?id={project_id}",
        Notification.is_read == false(),
    ).update({Notification.is_read: True}, synchronize_session=False)

    db.commit()
    return {"unread_count": 0}

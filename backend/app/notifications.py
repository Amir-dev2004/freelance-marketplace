from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, false, func
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_regular_user
from app.models import Notification, User

router = APIRouter(prefix="/notifications", tags=["Notifications"])


def notify(
    db: Session,
    user_id: int,
    type_: str,
    message: str,
    link: str | None = None,
    dedupe: bool = False,
) -> None:
    """اعلان را در همان تراکنشِ جاری ثبت می‌کند (commit را فراخواننده انجام می‌دهد).

    dedupe=True: اگر اعلان خوانده‌نشدهٔ مشابهی (همین نوع و لینک) وجود داشته باشد، اعلان تازه ساخته نمی‌شود.
    """
    if dedupe:
        existing = (
            db.query(Notification.id)
            .filter(
                Notification.user_id == user_id,
                Notification.type == type_,
                Notification.link == link,
                Notification.is_read == false(),
            )
            .first()
        )
        if existing:
            return

    db.add(Notification(user_id=user_id, type=type_, message=message[:300], link=link))


@router.get("")
def list_notifications(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=50),
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    query = db.query(Notification).filter(Notification.user_id == user.id)

    total = query.order_by(None).with_entities(func.count(Notification.id)).scalar() or 0
    rows = (
        query.order_by(desc(Notification.created_at), desc(Notification.id))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    return {
        "items": [
            {
                "id": n.id,
                "type": n.type,
                "message": n.message,
                "link": n.link,
                "is_read": bool(n.is_read),
                "created_at": n.created_at,
            }
            for n in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size,
    }


@router.get("/unread-count")
def unread_count(user: User = Depends(require_regular_user), db: Session = Depends(get_db)):
    count = (
        db.query(func.count(Notification.id))
        .filter(Notification.user_id == user.id, Notification.is_read == false())
        .scalar()
    )
    return {"unread": count}


@router.post("/read-all")
def mark_all_read(user: User = Depends(require_regular_user), db: Session = Depends(get_db)):
    db.query(Notification).filter(
        Notification.user_id == user.id, Notification.is_read == false()
    ).update({Notification.is_read: True}, synchronize_session=False)
    db.commit()
    return {"message": "همهٔ اعلان‌ها خوانده شد.", "unread": 0}


@router.patch("/{notification_id}/read")
def mark_read(
    notification_id: int,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    # فقط اعلان‌های خودِ کاربر
    updated = (
        db.query(Notification)
        .filter(Notification.id == notification_id, Notification.user_id == user.id)
        .update({Notification.is_read: True}, synchronize_session=False)
    )
    if updated != 1:
        db.rollback()
        raise HTTPException(status_code=404, detail="اعلان پیدا نشد.")
    db.commit()
    return {"message": "اعلان خوانده شد."}

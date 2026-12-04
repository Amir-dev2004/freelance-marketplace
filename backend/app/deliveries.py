"""تحویل کار و درخواست اصلاح. تاریخچهٔ همهٔ تحویل‌ها (و نتیجهٔ بررسی هر کدام) حفظ می‌شود."""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.attachments import add_attachment, files_by_owner, files_payload, remove_attachment
from app.database import get_db
from app.dependencies import get_current_user, require_regular_user
from app.models import Delivery, DeliveryFile, Project, User
from app.notifications import notify
from app.schemas import DeliveryRequest, RevisionRequest
from app.uploads import delete_file, file_response
from app.workspace import get_participation, move_project

router = APIRouter(tags=["Deliveries"])

FILE_DIR = "deliveries"
DELIVERABLE_STATUSES = ("In Progress", "Revision Requested")


def deliveries_payload(db: Session, deliveries: list[Delivery]) -> list[dict]:
    grouped = files_by_owner(db, DeliveryFile, "delivery_id", [d.id for d in deliveries])
    return [
        {
            "id": d.id,
            "version": d.version_number,
            "description": d.description,
            "link_url": d.link_url,
            "status": d.status,
            "revision_note": d.revision_note,
            "created_at": d.created_at,
            "submitted_at": d.submitted_at,
            "reviewed_at": d.reviewed_at,
            "files": files_payload(grouped[d.id], "deliveries"),
        }
        for d in deliveries
    ]


def _one(db: Session, delivery: Delivery) -> dict:
    return deliveries_payload(db, [delivery])[0]


def _own_draft(db: Session, delivery_id: int, user: User) -> Delivery:
    """تحویلِ ناتمامِ خودِ فریلنسر منتخب (فقط تا قبل از ارسال قابل تغییر است)."""
    delivery = db.query(Delivery).filter(Delivery.id == delivery_id).first()
    if not delivery:
        raise HTTPException(status_code=404, detail="تحویل پیدا نشد.")

    part = get_participation(db, delivery.project_id, user)
    if part.role != "freelancer" or delivery.freelancer_id != user.id:
        raise HTTPException(status_code=403, detail="فقط فریلنسر منتخب می‌تواند کار را تحویل دهد.")
    if delivery.status != "Draft":
        raise HTTPException(status_code=400, detail="این تحویل قبلاً ارسال شده و قابل تغییر نیست.")
    return delivery


def _discard_drafts(db: Session, project_id: int, freelancer_id: int) -> list[str]:
    """تحویل‌های ناتمام قبلی را حذف می‌کند و نام فایل‌های ذخیره‌شده را برمی‌گرداند."""
    drafts = (
        db.query(Delivery.id)
        .filter(
            Delivery.project_id == project_id,
            Delivery.freelancer_id == freelancer_id,
            Delivery.status == "Draft",
        )
        .all()
    )
    ids = [row[0] for row in drafts]
    if not ids:
        return []

    names = [f.stored_name for f in db.query(DeliveryFile).filter(DeliveryFile.delivery_id.in_(ids))]
    db.query(DeliveryFile).filter(DeliveryFile.delivery_id.in_(ids)).delete(synchronize_session=False)
    db.query(Delivery).filter(Delivery.id.in_(ids)).delete(synchronize_session=False)
    return names


# ---------- فریلنسر: ساخت و ارسال تحویل ----------

@router.post("/projects/{project_id}/deliveries", status_code=201)
def create_delivery(
    project_id: int,
    data: DeliveryRequest,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    """مرحلهٔ ۱: ساخت تحویل (پیش‌نویس، برای کارفرما نامرئی). بعد فایل‌ها آپلود و در پایان submit می‌شود."""
    part = get_participation(db, project_id, user)

    if part.role != "freelancer":
        raise HTTPException(status_code=403, detail="فقط فریلنسر منتخب می‌تواند کار را تحویل دهد.")
    if part.project.project_status not in DELIVERABLE_STATUSES:
        raise HTTPException(
            status_code=400, detail="در وضعیت فعلی پروژه امکان تحویل کار وجود ندارد."
        )

    old_files = _discard_drafts(db, project_id, user.id)

    submitted = (
        db.query(func.count(Delivery.id))
        .filter(Delivery.project_id == project_id, Delivery.status != "Draft")
        .scalar()
    )
    delivery = Delivery(
        project_id=project_id,
        freelancer_id=user.id,
        version_number=submitted + 1,
        description=data.description,
        link_url=data.link_url,
        status="Draft",
    )
    db.add(delivery)
    db.commit()

    for name in old_files:
        delete_file(FILE_DIR, name)

    return {"message": "تحویل ساخته شد.", "item": _one(db, delivery)}


@router.post("/deliveries/{delivery_id}/files", status_code=201)
async def upload_delivery_file(
    delivery_id: int,
    request: Request,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    """بدنهٔ درخواست خودِ فایل است (JPG، PNG، PDF یا ZIP)."""
    delivery = _own_draft(db, delivery_id, user)
    await add_attachment(
        request, db, file_model=DeliveryFile, owner_field="delivery_id",
        owner_id=delivery.id, subdir=FILE_DIR,
    )
    return {"message": "فایل اضافه شد.", "item": _one(db, delivery)}


@router.delete("/deliveries/{delivery_id}/files/{file_id}")
def delete_delivery_file(
    delivery_id: int,
    file_id: int,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    delivery = _own_draft(db, delivery_id, user)
    remove_attachment(
        db, file_model=DeliveryFile, owner_field="delivery_id",
        owner_id=delivery.id, file_id=file_id, subdir=FILE_DIR,
    )
    return {"message": "فایل حذف شد.", "item": _one(db, delivery)}


@router.post("/deliveries/{delivery_id}/submit")
def submit_delivery(
    delivery_id: int,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    """مرحلهٔ آخر: ارسال تحویل برای کارفرما (پروژه به Submitted می‌رود)."""
    delivery = _own_draft(db, delivery_id, user)
    part = get_participation(db, delivery.project_id, user)

    has_files = (
        db.query(func.count(DeliveryFile.id)).filter(DeliveryFile.delivery_id == delivery.id).scalar() > 0
    )
    if not (delivery.description or delivery.link_url or has_files):
        raise HTTPException(
            status_code=400, detail="توضیحات، لینک یا حداقل یک فایل برای تحویل لازم است."
        )

    try:
        changed = (
            db.query(Delivery)
            .filter(Delivery.id == delivery.id, Delivery.status == "Draft")
            .update(
                {Delivery.status: "Submitted", Delivery.submitted_at: func.sysdatetime()},
                synchronize_session=False,
            )
        )
        if changed != 1 or not move_project(db, delivery.project_id, "Submitted"):
            raise HTTPException(
                status_code=409,
                detail="وضعیت پروژه اجازهٔ تحویل نمی‌دهد یا هم‌زمان تغییر کرده است.",
            )

        notify(
            db, part.client.id, "delivery",
            f"نتیجهٔ کار پروژهٔ «{part.project.title}» (نسخهٔ {delivery.version_number}) تحویل داده شد.",
            f"workspace.html?id={delivery.project_id}",
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {"message": "کار تحویل داده شد و برای کارفرما ارسال شد.", "project_status": "Submitted"}


@router.delete("/deliveries/{delivery_id}")
def discard_delivery(
    delivery_id: int,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    """حذف تحویل ناتمام (مثلاً وقتی آپلود فایل نیمه‌کاره ماند)."""
    delivery = _own_draft(db, delivery_id, user)
    names = [f.stored_name for f in db.query(DeliveryFile).filter(DeliveryFile.delivery_id == delivery.id)]

    db.query(DeliveryFile).filter(DeliveryFile.delivery_id == delivery.id).delete(synchronize_session=False)
    db.delete(delivery)
    db.commit()

    for name in names:
        delete_file(FILE_DIR, name)
    return {"message": "تحویل ناتمام حذف شد."}


# ---------- تاریخچه ----------

@router.get("/projects/{project_id}/deliveries")
def list_deliveries(
    project_id: int, user: User = Depends(require_regular_user), db: Session = Depends(get_db)
):
    get_participation(db, project_id, user)

    deliveries = (
        db.query(Delivery)
        .filter(Delivery.project_id == project_id, Delivery.status != "Draft")
        .order_by(desc(Delivery.version_number), desc(Delivery.id))
        .all()
    )
    return {"items": deliveries_payload(db, deliveries)}


# ---------- کارفرما: تأیید یا درخواست اصلاح ----------

def _reviewable(db: Session, delivery_id: int, user: User):
    delivery = db.query(Delivery).filter(Delivery.id == delivery_id).first()
    if not delivery:
        raise HTTPException(status_code=404, detail="تحویل پیدا نشد.")

    part = get_participation(db, delivery.project_id, user)
    if part.role != "client":
        raise HTTPException(
            status_code=403, detail="فقط کارفرمای مالک پروژه می‌تواند نتیجه را تأیید یا اصلاح بخواهد."
        )
    if delivery.status != "Submitted":
        raise HTTPException(status_code=400, detail="این تحویل در انتظار بررسی نیست.")
    return delivery, part


def _decide(db: Session, delivery: Delivery, new_status: str, project_target: str, values: dict) -> None:
    """وضعیت تحویل و پروژه در یک تراکنش و فقط از وضعیت‌های مجاز تغییر می‌کند."""
    changed = (
        db.query(Delivery)
        .filter(Delivery.id == delivery.id, Delivery.status == "Submitted")
        .update(
            {Delivery.status: new_status, Delivery.reviewed_at: func.sysdatetime(), **values},
            synchronize_session=False,
        )
    )
    if changed != 1 or not move_project(db, delivery.project_id, project_target):
        raise HTTPException(
            status_code=409,
            detail="وضعیت تحویل یا پروژه هم‌زمان تغییر کرد. صفحه را تازه کن و دوباره تلاش کن.",
        )


@router.post("/deliveries/{delivery_id}/approve")
def approve_delivery(
    delivery_id: int, user: User = Depends(require_regular_user), db: Session = Depends(get_db)
):
    delivery, part = _reviewable(db, delivery_id, user)
    try:
        _decide(db, delivery, "Approved", "Completed", {})
        notify(
            db, part.freelancer.id, "completed",
            f"کارفرما نتیجهٔ پروژهٔ «{part.project.title}» را تأیید کرد؛ پروژه تکمیل شد.",
            f"workspace.html?id={delivery.project_id}",
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {"message": "نتیجهٔ کار تأیید و پروژه تکمیل شد.", "project_status": "Completed"}


@router.post("/deliveries/{delivery_id}/request-revision")
def request_revision(
    delivery_id: int,
    data: RevisionRequest,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    delivery, part = _reviewable(db, delivery_id, user)
    try:
        _decide(db, delivery, "Revision Requested", "Revision Requested", {Delivery.revision_note: data.note})
        notify(
            db, part.freelancer.id, "revision",
            f"برای پروژهٔ «{part.project.title}» درخواست اصلاح ثبت شد.",
            f"workspace.html?id={delivery.project_id}",
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {"message": "درخواست اصلاح ثبت شد.", "project_status": "Revision Requested"}


# ---------- فایل‌ها ----------

@router.get("/files/deliveries/{file_id}")
def get_delivery_file(
    file_id: int,
    download: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(DeliveryFile, Delivery, Project.client_id)
        .join(Delivery, Delivery.id == DeliveryFile.delivery_id)
        .join(Project, Project.id == Delivery.project_id)
        .filter(DeliveryFile.id == file_id)
        .first()
    )

    # فقط کارفرمای پروژه و فریلنسر همان تحویل؛ فایل تحویلِ ناتمام فقط برای فریلنسر
    if row is None:
        raise HTTPException(status_code=404, detail="فایل پیدا نشد.")
    file, delivery, client_id = row

    allowed = delivery.freelancer_id == user.id or (client_id == user.id and delivery.status != "Draft")
    if not allowed:
        raise HTTPException(status_code=404, detail="فایل پیدا نشد.")

    return file_response(FILE_DIR, file.stored_name, file.mime_type, file.original_name, download)

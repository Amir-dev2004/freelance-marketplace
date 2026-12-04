from collections import defaultdict
from urllib.parse import unquote

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user, require_regular_user
from app.file_types import IMAGE_EXTENSIONS, safe_display_name
from app.models import PortfolioImage, PortfolioItem, User
from app.schemas import PortfolioRequest
from app.uploads import (
    delete_file,
    file_response,
    read_upload_body,
    save_file,
    validate_upload,
)

router = APIRouter(tags=["Portfolio"])

IMAGE_DIR = "portfolio"


# ---------- توابع کمکی ----------

def images_by_item(db: Session, item_ids: list[int]) -> dict[int, list[PortfolioImage]]:
    grouped = defaultdict(list)
    if not item_ids:
        return grouped
    rows = (
        db.query(PortfolioImage)
        .filter(PortfolioImage.portfolio_item_id.in_(item_ids))
        .order_by(PortfolioImage.id)
        .all()
    )
    for image in rows:
        grouped[image.portfolio_item_id].append(image)
    return grouped


def portfolio_payload(items: list[PortfolioItem], grouped: dict) -> list[dict]:
    return [
        {
            "id": item.id,
            "title": item.title,
            "description": item.description,
            "url": item.url,
            "is_public": bool(item.is_public),
            "created_at": item.created_at,
            "images": [
                {
                    "id": image.id,
                    "name": image.original_name,
                    "url": f"/files/portfolio/{image.id}",
                }
                for image in grouped[item.id]
            ],
        }
        for item in items
    ]


def _own_item(db: Session, item_id: int, user: User) -> PortfolioItem:
    item = db.query(PortfolioItem).filter(PortfolioItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="نمونه‌کار پیدا نشد.")
    if item.user_id != user.id:
        raise HTTPException(status_code=403, detail="این نمونه‌کار متعلق به تو نیست.")
    return item


def _item_response(db: Session, item: PortfolioItem) -> dict:
    return portfolio_payload([item], images_by_item(db, [item.id]))[0]


# ---------- مدیریت نمونه‌کارها (فقط مالک) ----------

@router.get("/portfolio")
def list_my_portfolio(
    user: User = Depends(require_regular_user), db: Session = Depends(get_db)
):
    items = (
        db.query(PortfolioItem)
        .filter(PortfolioItem.user_id == user.id)
        .order_by(desc(PortfolioItem.created_at), desc(PortfolioItem.id))
        .all()
    )
    return {"items": portfolio_payload(items, images_by_item(db, [i.id for i in items]))}


@router.post("/portfolio", status_code=201)
def create_portfolio_item(
    data: PortfolioRequest,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    count = (
        db.query(func.count(PortfolioItem.id))
        .filter(PortfolioItem.user_id == user.id)
        .scalar()
    )
    if count >= settings.MAX_PORTFOLIO_ITEMS:
        raise HTTPException(
            status_code=400,
            detail=f"حداکثر {settings.MAX_PORTFOLIO_ITEMS} نمونه‌کار می‌توانی ثبت کنی.",
        )

    item = PortfolioItem(
        user_id=user.id,
        title=data.title,
        description=data.description,
        url=data.url,
        is_public=data.is_public,
    )
    db.add(item)
    db.commit()

    return {"message": "نمونه‌کار ثبت شد.", "item": _item_response(db, item)}


@router.put("/portfolio/{item_id}")
def update_portfolio_item(
    item_id: int,
    data: PortfolioRequest,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    item = _own_item(db, item_id, user)

    item.title = data.title
    item.description = data.description
    item.url = data.url
    item.is_public = data.is_public
    db.commit()

    return {"message": "نمونه‌کار ویرایش شد.", "item": _item_response(db, item)}


@router.delete("/portfolio/{item_id}")
def delete_portfolio_item(
    item_id: int,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    item = _own_item(db, item_id, user)
    images = images_by_item(db, [item.id])[item.id]
    stored_names = [image.stored_name for image in images]

    db.query(PortfolioImage).filter(PortfolioImage.portfolio_item_id == item.id).delete(
        synchronize_session=False
    )
    db.delete(item)
    db.commit()

    for name in stored_names:  # فایل‌ها بعد از موفقیت حذف رکورد پاک می‌شوند
        delete_file(IMAGE_DIR, name)

    return {"message": "نمونه‌کار حذف شد."}


# ---------- تصاویر نمونه‌کار ----------

@router.post("/portfolio/{item_id}/images", status_code=201)
async def upload_portfolio_image(
    item_id: int,
    request: Request,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    """بدنهٔ درخواست خودِ فایل است (JPG یا PNG)؛ نام اصلی در هدر X-File-Name می‌آید."""
    item = _own_item(db, item_id, user)

    current = (
        db.query(func.count(PortfolioImage.id))
        .filter(PortfolioImage.portfolio_item_id == item.id)
        .scalar()
    )
    if current >= settings.MAX_IMAGES_PER_PORTFOLIO_ITEM:
        raise HTTPException(
            status_code=400,
            detail=f"هر نمونه‌کار حداکثر {settings.MAX_IMAGES_PER_PORTFOLIO_ITEM} تصویر دارد.",
        )

    data = await read_upload_body(request)
    extension, mime = validate_upload(data, IMAGE_EXTENSIONS)

    display_name = safe_display_name(unquote(request.headers.get("x-file-name", "")), extension)
    stored_name = save_file(IMAGE_DIR, data, extension)

    try:
        image = PortfolioImage(
            portfolio_item_id=item.id,
            stored_name=stored_name,
            original_name=display_name,
            mime_type=mime,
            size_bytes=len(data),
        )
        db.add(image)
        db.commit()
    except Exception:
        db.rollback()
        delete_file(IMAGE_DIR, stored_name)  # فایل بدون رکورد باقی نماند
        raise

    return {"message": "تصویر اضافه شد.", "item": _item_response(db, item)}


@router.delete("/portfolio/{item_id}/images/{image_id}")
def delete_portfolio_image(
    item_id: int,
    image_id: int,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    item = _own_item(db, item_id, user)
    image = (
        db.query(PortfolioImage)
        .filter(PortfolioImage.id == image_id, PortfolioImage.portfolio_item_id == item.id)
        .first()
    )
    if not image:
        raise HTTPException(status_code=404, detail="تصویر پیدا نشد.")

    stored_name = image.stored_name
    db.delete(image)
    db.commit()
    delete_file(IMAGE_DIR, stored_name)

    return {"message": "تصویر حذف شد.", "item": _item_response(db, item)}


@router.get("/files/portfolio/{image_id}")
def get_portfolio_image(
    image_id: int,
    download: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(PortfolioImage, PortfolioItem)
        .join(PortfolioItem, PortfolioItem.id == PortfolioImage.portfolio_item_id)
        .filter(PortfolioImage.id == image_id)
        .first()
    )

    # تصویر نمونه‌کارِ غیرعمومی فقط برای مالکش قابل مشاهده است (وجودش هم فاش نمی‌شود)
    if row is None or (not row[1].is_public and row[1].user_id != user.id):
        raise HTTPException(status_code=404, detail="فایل پیدا نشد.")

    image = row[0]
    return file_response(IMAGE_DIR, image.stored_name, image.mime_type, image.original_name, download)

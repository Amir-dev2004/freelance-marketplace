from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.attachments import add_attachment, files_by_owner, files_payload, remove_attachment
from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user, require_regular_user
from app.models import Certificate, CertificateFile, User
from app.schemas import CertificateRequest
from app.uploads import delete_file, file_response

router = APIRouter(tags=["Certificates"])

FILE_DIR = "certificates"


def certificates_payload(db: Session, certificates: list[Certificate]) -> list[dict]:
    grouped = files_by_owner(db, CertificateFile, "certificate_id", [c.id for c in certificates])
    return [
        {
            "id": c.id,
            "title": c.title,
            "issuer": c.issuer,
            "issue_date": c.issue_date,
            "expiry_date": c.expiry_date,
            "description": c.description,
            "is_public": bool(c.is_public),
            "files": files_payload(grouped[c.id], "certificates"),
        }
        for c in certificates
    ]


def _own_certificate(db: Session, certificate_id: int, user: User) -> Certificate:
    certificate = db.query(Certificate).filter(Certificate.id == certificate_id).first()
    if not certificate:
        raise HTTPException(status_code=404, detail="گواهینامه پیدا نشد.")
    if certificate.user_id != user.id:
        raise HTTPException(status_code=403, detail="این گواهینامه متعلق به تو نیست.")
    return certificate


def _one(db: Session, certificate: Certificate) -> dict:
    return certificates_payload(db, [certificate])[0]


@router.get("/certificates")
def list_my_certificates(
    user: User = Depends(require_regular_user), db: Session = Depends(get_db)
):
    certificates = (
        db.query(Certificate)
        .filter(Certificate.user_id == user.id)
        .order_by(desc(Certificate.uploaded_at), desc(Certificate.id))
        .all()
    )
    return {"items": certificates_payload(db, certificates)}


@router.post("/certificates", status_code=201)
def create_certificate(
    data: CertificateRequest,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    count = (
        db.query(func.count(Certificate.id)).filter(Certificate.user_id == user.id).scalar()
    )
    if count >= settings.MAX_CERTIFICATES:
        raise HTTPException(
            status_code=400,
            detail=f"حداکثر {settings.MAX_CERTIFICATES} گواهینامه می‌توانی ثبت کنی.",
        )

    certificate = Certificate(
        user_id=user.id,
        title=data.title,
        issuer=data.issuer,
        issue_date=data.issue_date,
        expiry_date=data.expiry_date,
        description=data.description,
        is_public=data.is_public,
    )
    db.add(certificate)
    db.commit()

    return {"message": "گواهینامه ثبت شد.", "item": _one(db, certificate)}


@router.put("/certificates/{certificate_id}")
def update_certificate(
    certificate_id: int,
    data: CertificateRequest,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    certificate = _own_certificate(db, certificate_id, user)

    certificate.title = data.title
    certificate.issuer = data.issuer
    certificate.issue_date = data.issue_date
    certificate.expiry_date = data.expiry_date
    certificate.description = data.description
    certificate.is_public = data.is_public
    db.commit()

    return {"message": "گواهینامه ویرایش شد.", "item": _one(db, certificate)}


@router.delete("/certificates/{certificate_id}")
def delete_certificate(
    certificate_id: int,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    certificate = _own_certificate(db, certificate_id, user)
    stored_names = [
        f.stored_name
        for f in db.query(CertificateFile).filter(CertificateFile.certificate_id == certificate.id)
    ]

    db.query(CertificateFile).filter(CertificateFile.certificate_id == certificate.id).delete(
        synchronize_session=False
    )
    db.delete(certificate)
    db.commit()

    for name in stored_names:
        delete_file(FILE_DIR, name)

    return {"message": "گواهینامه حذف شد."}


@router.post("/certificates/{certificate_id}/files", status_code=201)
async def upload_certificate_file(
    certificate_id: int,
    request: Request,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    """بدنهٔ درخواست خودِ فایل است (JPG، PNG، PDF یا ZIP)؛ می‌شود چند فایل اضافه کرد."""
    certificate = _own_certificate(db, certificate_id, user)
    await add_attachment(
        request, db, file_model=CertificateFile, owner_field="certificate_id",
        owner_id=certificate.id, subdir=FILE_DIR,
    )
    return {"message": "فایل اضافه شد.", "item": _one(db, certificate)}


@router.delete("/certificates/{certificate_id}/files/{file_id}")
def delete_certificate_file(
    certificate_id: int,
    file_id: int,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    certificate = _own_certificate(db, certificate_id, user)
    remove_attachment(
        db, file_model=CertificateFile, owner_field="certificate_id",
        owner_id=certificate.id, file_id=file_id, subdir=FILE_DIR,
    )
    return {"message": "فایل حذف شد.", "item": _one(db, certificate)}


@router.get("/files/certificates/{file_id}")
def get_certificate_file(
    file_id: int,
    download: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(CertificateFile, Certificate)
        .join(Certificate, Certificate.id == CertificateFile.certificate_id)
        .filter(CertificateFile.id == file_id)
        .first()
    )

    # مدرک غیرعمومی فقط برای صاحبش قابل دسترسی است (وجودش هم فاش نمی‌شود)
    if row is None or (not row[1].is_public and row[1].user_id != user.id):
        raise HTTPException(status_code=404, detail="فایل پیدا نشد.")

    file = row[0]
    return file_response(FILE_DIR, file.stored_name, file.mime_type, file.original_name, download)

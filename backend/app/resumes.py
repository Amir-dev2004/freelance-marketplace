from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from app.attachments import add_attachment, files_by_owner, files_payload, remove_attachment
from app.config import settings
from app.database import get_db
from app.dependencies import get_current_user, require_regular_user
from app.models import Resume, ResumeFile, User
from app.schemas import ResumeRequest
from app.security import utcnow
from app.uploads import delete_file, file_response

router = APIRouter(tags=["Resumes"])

FILE_DIR = "resumes"


def resumes_payload(db: Session, resumes: list[Resume]) -> list[dict]:
    grouped = files_by_owner(db, ResumeFile, "resume_id", [r.id for r in resumes])
    return [
        {
            "id": r.id,
            "title": r.title,
            "content": r.content,
            "is_public": bool(r.is_public),
            "created_at": r.created_at,
            "files": files_payload(grouped[r.id], "resumes"),
        }
        for r in resumes
    ]


def _own_resume(db: Session, resume_id: int, user: User) -> Resume:
    resume = db.query(Resume).filter(Resume.id == resume_id).first()
    if not resume:
        raise HTTPException(status_code=404, detail="رزومه پیدا نشد.")
    if resume.user_id != user.id:
        raise HTTPException(status_code=403, detail="این رزومه متعلق به تو نیست.")
    return resume


def _one(db: Session, resume: Resume) -> dict:
    return resumes_payload(db, [resume])[0]


@router.get("/resumes")
def list_my_resumes(user: User = Depends(require_regular_user), db: Session = Depends(get_db)):
    resumes = (
        db.query(Resume)
        .filter(Resume.user_id == user.id)
        .order_by(desc(Resume.created_at), desc(Resume.id))
        .all()
    )
    return {"items": resumes_payload(db, resumes)}


@router.post("/resumes", status_code=201)
def create_resume(
    data: ResumeRequest,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    count = db.query(func.count(Resume.id)).filter(Resume.user_id == user.id).scalar()
    if count >= settings.MAX_RESUMES:
        raise HTTPException(
            status_code=400, detail=f"حداکثر {settings.MAX_RESUMES} رزومه می‌توانی ثبت کنی."
        )

    resume = Resume(
        user_id=user.id, title=data.title, content=data.content, is_public=data.is_public
    )
    db.add(resume)
    db.commit()

    return {"message": "رزومه ثبت شد.", "item": _one(db, resume)}


@router.put("/resumes/{resume_id}")
def update_resume(
    resume_id: int,
    data: ResumeRequest,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    resume = _own_resume(db, resume_id, user)

    resume.title = data.title
    resume.content = data.content
    resume.is_public = data.is_public
    resume.updated_at = utcnow()
    db.commit()

    return {"message": "رزومه ویرایش شد.", "item": _one(db, resume)}


@router.delete("/resumes/{resume_id}")
def delete_resume(
    resume_id: int,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    resume = _own_resume(db, resume_id, user)
    stored_names = [
        f.stored_name for f in db.query(ResumeFile).filter(ResumeFile.resume_id == resume.id)
    ]

    db.query(ResumeFile).filter(ResumeFile.resume_id == resume.id).delete(
        synchronize_session=False
    )
    db.delete(resume)
    db.commit()

    for name in stored_names:
        delete_file(FILE_DIR, name)

    return {"message": "رزومه حذف شد."}


@router.post("/resumes/{resume_id}/files", status_code=201)
async def upload_resume_file(
    resume_id: int,
    request: Request,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    """بدنهٔ درخواست خودِ فایل است (JPG، PNG، PDF یا ZIP)؛ می‌شود چند فایل اضافه کرد."""
    resume = _own_resume(db, resume_id, user)
    await add_attachment(
        request, db, file_model=ResumeFile, owner_field="resume_id",
        owner_id=resume.id, subdir=FILE_DIR,
    )
    return {"message": "فایل اضافه شد.", "item": _one(db, resume)}


@router.delete("/resumes/{resume_id}/files/{file_id}")
def delete_resume_file(
    resume_id: int,
    file_id: int,
    user: User = Depends(require_regular_user),
    db: Session = Depends(get_db),
):
    resume = _own_resume(db, resume_id, user)
    remove_attachment(
        db, file_model=ResumeFile, owner_field="resume_id",
        owner_id=resume.id, file_id=file_id, subdir=FILE_DIR,
    )
    return {"message": "فایل حذف شد.", "item": _one(db, resume)}


@router.get("/files/resumes/{file_id}")
def get_resume_file(
    file_id: int,
    download: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    row = (
        db.query(ResumeFile, Resume)
        .join(Resume, Resume.id == ResumeFile.resume_id)
        .filter(ResumeFile.id == file_id)
        .first()
    )

    # رزومهٔ غیرعمومی فقط برای صاحبش قابل دسترسی است (وجودش هم فاش نمی‌شود)
    if row is None or (not row[1].is_public and row[1].user_id != user.id):
        raise HTTPException(status_code=404, detail="فایل پیدا نشد.")

    file = row[0]
    return file_response(FILE_DIR, file.stored_name, file.mime_type, file.original_name, download)

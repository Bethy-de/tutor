from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import teacher_user
from app.api.serializers import teacher_application, teacher_profile
from app.core.config import get_settings
from app.core.ratelimit import limit
from app.database.session import get_db
from app.models import TeacherApplication, User
from app.schemas import ApplyIn, TextIn
from app.services import accounts, files, workflow

router = APIRouter(prefix="/teacher", tags=["teacher"])


def read_upload(upload: UploadFile) -> bytes:
    cap = get_settings().max_upload_mb * 1024 * 1024
    data = upload.file.read(cap + 1)
    if len(data) > cap:
        raise HTTPException(413, f"File is larger than {get_settings().max_upload_mb} MB")
    return data


@router.get("/profile")
def get_profile(user: User = Depends(teacher_user)):
    return teacher_profile(user.teacher_profile) if user.teacher_profile else None


@router.put("/profile", dependencies=[Depends(limit("profile", 20, 600))])
def put_profile(
    age: int = Form(), qualification: str = Form(max_length=120), institution: str = Form(max_length=160),
    field_of_study: str = Form(max_length=160), experience: str = Form(max_length=2000),
    subjects: str = Form(max_length=400), residential_area: str = Form(max_length=160),
    gender: str | None = Form(default=None, max_length=20), photo: UploadFile | None = File(default=None),
    cv: UploadFile | None = File(default=None), user: User = Depends(teacher_user),
    db: Session = Depends(get_db),
):
    if not photo and not (user.teacher_profile and user.teacher_profile.photo_file):
        raise HTTPException(422, "A profile picture is required")
    data = dict(age=age, qualification=qualification, institution=institution, field_of_study=field_of_study,
                experience=experience, subjects=subjects, residential_area=residential_area, gender=gender)
    if photo:
        data["photo_file"] = files.save_image(read_upload(photo))[0]
    if cv:
        data["cv_file"] = files.save_document(read_upload(cv))
    return teacher_profile(accounts.save_teacher_profile(db, user, data))


@router.get("/profile/photo")
def my_photo(user: User = Depends(teacher_user)):
    if not user.teacher_profile or not user.teacher_profile.photo_file:
        raise HTTPException(404, "No photo")
    return FileResponse(files.path_of(user.teacher_profile.photo_file), media_type="image/jpeg")


@router.get("/applications")
def applications(user: User = Depends(teacher_user), db: Session = Depends(get_db)):
    if not user.teacher_profile:
        return []
    q = (select(TeacherApplication).where(TeacherApplication.teacher_id == user.teacher_profile.id)
         .order_by(TeacherApplication.id.desc()))
    return [teacher_application(a) for a in db.scalars(q)]


@router.post("/jobs/{job_id}/apply", status_code=201, dependencies=[Depends(limit("apply", 20, 600))])
def apply(job_id: int, body: ApplyIn, user: User = Depends(teacher_user), db: Session = Depends(get_db)):
    return teacher_application(workflow.apply_for_job(db, user, job_id, body.cover_note))


@router.post("/applications/{application_id}/info")
def info(application_id: int, body: TextIn, user: User = Depends(teacher_user), db: Session = Depends(get_db)):
    return teacher_application(workflow.answer_info(db, user, application_id, body.text))


@router.post("/applications/{application_id}/payment", status_code=201,
             dependencies=[Depends(limit("payment", 10, 600))])
def payment(application_id: int, screenshot: UploadFile = File(), user: User = Depends(teacher_user),
            db: Session = Depends(get_db)):
    pay = workflow.submit_payment(db, user, application_id, read_upload(screenshot))
    return teacher_application(db.get(TeacherApplication, pay.application_id, populate_existing=True))

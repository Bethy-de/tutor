"""Explicit allow-lists of what each audience may see."""
from app.models import (
    ApplicationStatus as A, Job, JobStatus, ParentRequest, PaymentRecord, TeacherApplication,
    TeacherProfile,
)
from app.services.workflow import OPEN_FOR_APPLICATIONS


def money(v) -> float:
    return float(v)


def location(req: ParentRequest) -> dict:
    return {"sub_city": req.neighborhood.sub_city.name, "neighborhood": req.neighborhood.name,
            "sub_city_id": req.neighborhood.sub_city_id, "neighborhood_id": req.neighborhood_id}


def public_job(job: Job) -> dict:
    """Safe for the channel, teachers and anonymous visitors: no name, phone or coordinates."""
    r = job.request
    return {"id": job.id, "code": job.code, "status": job.status.value,
            "open": job.status in OPEN_FOR_APPLICATIONS, **location(r), "children": r.children,
            "days_per_week": job.days_per_week, "hours_per_day": float(job.hours_per_day),
            "hourly_rate": money(job.hourly_rate), "monthly_payment": money(job.monthly_payment),
            "commission_amount": money(job.commission_amount), "teacher_amount": money(job.teacher_amount),
            "published_at": job.published_at}


def parent_contact(req: ParentRequest) -> dict:
    lat, lng = float(req.latitude_enc), float(req.longitude_enc)
    return {"name": req.contact_name, "phone": req.contact_phone, "latitude": lat, "longitude": lng,
            "maps_url": f"https://www.google.com/maps?q={lat},{lng}"}


def parent_view(req: ParentRequest) -> dict:
    """The parent's own request. The internal rejection reason is deliberately omitted."""
    data = public_job(req.job)
    for k in ("commission_amount", "teacher_amount"):
        data.pop(k)
    teacher = None
    if req.job.assigned_application_id:
        app = next(a for a in req.job.applications if a.id == req.job.assigned_application_id)
        t = app.teacher
        teacher = {"name": t.user.full_name, "phone": t.user.phone, "qualification": t.qualification,
                   "subjects": t.subjects}
    return {**data, "request_id": req.id, "request_status": req.status.value, "created_at": req.created_at,
            "contact": parent_contact(req), "teacher": teacher}


def teacher_profile(p: TeacherProfile) -> dict:
    return {"id": p.id, "full_name": p.user.full_name, "phone": p.user.phone, "gender": p.gender,
            "age": p.age, "qualification": p.qualification, "institution": p.institution,
            "field_of_study": p.field_of_study, "experience": p.experience, "subjects": p.subjects,
            "residential_area": p.residential_area, "has_photo": bool(p.photo_file),
            "has_cv": bool(p.cv_file), "telegram_linked": bool(p.user.telegram_id),
            "is_active": p.user.is_active, "user_id": p.user_id}


def payment_view(pay: PaymentRecord) -> dict:
    return {"id": pay.id, "status": pay.status.value, "expected_amount": money(pay.expected_amount),
            "rejection_reason": pay.rejection_reason, "created_at": pay.created_at,
            "reviewed_at": pay.reviewed_at}


def teacher_application(app: TeacherApplication) -> dict:
    """What the applying teacher sees. Bank data and parent contact appear only when unlocked."""
    bank = contact = None
    if app.status in (A.PAYMENT_PENDING, A.PAYMENT_SUBMITTED) and app.bank_account:
        b = app.bank_account
        bank = {"bank_name": b.bank_name, "holder_name": b.holder_name, "account_number": b.account_number,
                "instructions": b.instructions}
    if (app.job.assigned_application_id == app.id and app.status == A.PAYMENT_VERIFIED
            and app.job.status in (JobStatus.ASSIGNED, JobStatus.CLOSED)):
        contact = parent_contact(app.job.request)
    return {"id": app.id, "status": app.status.value, "job": public_job(app.job),
            "commission_amount": money(app.commission_amount), "info_request": app.info_request,
            "info_response": app.info_response, "rejection_reason": app.rejection_reason,
            "created_at": app.created_at, "bank": bank, "parent_contact": contact,
            "payments": [payment_view(p) for p in app.payments]}


# ----- admin views

def admin_request(req: ParentRequest) -> dict:
    return {**public_job(req.job), "request_id": req.id, "request_status": req.status.value,
            "created_at": req.created_at, "rejection_reason": req.rejection_reason,
            "contact": parent_contact(req)}


def admin_application(app: TeacherApplication) -> dict:
    return {"id": app.id, "status": app.status.value, "job": public_job(app.job),
            "teacher": teacher_profile(app.teacher), "cover_note": app.cover_note,
            "info_request": app.info_request, "info_response": app.info_response,
            "rejection_reason": app.rejection_reason, "commission_amount": money(app.commission_amount),
            "created_at": app.created_at, "payments": [payment_view(p) for p in app.payments]}


def admin_payment(p: PaymentRecord) -> dict:
    app = p.application
    return {**payment_view(p), "application_id": app.id, "job_code": app.job.code,
            "teacher_name": app.teacher.user.full_name, "teacher_phone": app.teacher.user.phone,
            "hourly_rate": money(p.hourly_rate), "hours_per_day": float(p.hours_per_day),
            "days_per_week": p.days_per_week, "weeks": p.weeks,
            "commission_percent": float(p.commission_percent), "monthly_payment": money(p.monthly_payment),
            "transaction_ref": p.transaction_ref, "reviewed_by": p.reviewed_by}

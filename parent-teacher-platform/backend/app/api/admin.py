from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import admin_user
from app.api.serializers import admin_application, admin_payment, admin_request, money
from app.core.config import get_settings
from app.database.session import get_db
from app.models import (
    AdminSetting, ApplicationStatus, AuditLog, BankAccount, Job, JobStatus, Neighborhood,
    NotificationStatus, ParentRequest, PaymentRecord, PaymentStatus, RequestStatus, SubCity,
    TeacherApplication, TeacherProfile, TelegramNotification, User,
)
from app.schemas import BankIn, BulkNamesIn, NameIn, SettingsIn, TextIn, VerifyIn
from app.services import files, workflow
from app.services.notify import audit
from app.services.workflow import admin_actor

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(admin_user)])
PAGE = 20


def paginate(db: Session, q, page: int, view) -> dict:
    total = db.scalar(select(func.count()).select_from(q.order_by(None).subquery()))
    rows = db.scalars(q.offset((max(page, 1) - 1) * PAGE).limit(PAGE))
    return {"items": [view(r) for r in rows], "total": total, "page": page, "page_size": PAGE}


def like(term: str) -> str:
    return "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def parse(enum, values: str):
    try:
        return [enum(v) for v in values.split(",") if v]
    except ValueError:
        raise HTTPException(422, "Unknown status filter")


@router.get("/overview")
def overview(db: Session = Depends(get_db)):
    def count(model, *where):
        return db.scalar(select(func.count()).select_from(model).where(*where))

    return {
        "pending_requests": count(ParentRequest, ParentRequest.status == RequestStatus.PENDING_ADMIN_APPROVAL),
        "pending_applications": count(
            TeacherApplication, TeacherApplication.status == ApplicationStatus.PENDING_ADMIN_APPROVAL),
        "bank_releases": count(TeacherApplication, TeacherApplication.status == ApplicationStatus.APPROVED),
        "pending_payments": count(PaymentRecord, PaymentRecord.status == PaymentStatus.SUBMITTED),
        "active_jobs": count(Job, Job.status.in_(workflow.OPEN_FOR_APPLICATIONS)),
        "assigned_jobs": count(Job, Job.status == JobStatus.ASSIGNED),
        "teachers": count(TeacherProfile),
        "revenue": money(db.scalar(select(func.coalesce(func.sum(PaymentRecord.expected_amount), 0))
                                   .where(PaymentRecord.status == PaymentStatus.VERIFIED))),
    }


@router.get("/reports")
def reports(db: Session = Depends(get_db)):
    jobs = db.execute(select(Job.status, func.count()).group_by(Job.status)).all()
    areas = db.execute(
        select(SubCity.name, func.count()).select_from(ParentRequest)
        .join(Neighborhood, Neighborhood.id == ParentRequest.neighborhood_id)
        .join(SubCity, SubCity.id == Neighborhood.sub_city_id)
        .group_by(SubCity.name).order_by(func.count().desc())).all()
    month = func.to_char(func.timezone("Africa/Addis_Ababa", PaymentRecord.reviewed_at), "YYYY-MM")
    revenue = db.execute(select(month, func.sum(PaymentRecord.expected_amount))
                         .where(PaymentRecord.status == PaymentStatus.VERIFIED)
                         .group_by(month).order_by(month)).all()
    return {"jobs_by_status": [{"label": s.value, "value": c} for s, c in jobs],
            "requests_by_sub_city": [{"label": n, "value": c} for n, c in areas],
            "revenue_by_month": [{"label": m, "value": money(v)} for m, v in revenue]}


@router.get("/requests")
def requests(status: str = "", q: str = "", sub_city_id: int | None = None, page: int = 1,
             db: Session = Depends(get_db)):
    stmt = (select(ParentRequest).join(Job, Job.id == ParentRequest.job_id)
            .join(Neighborhood, Neighborhood.id == ParentRequest.neighborhood_id)
            .order_by(ParentRequest.id.desc()))
    if status:
        stmt = stmt.where(ParentRequest.status.in_(parse(RequestStatus, status)))
    if q:
        stmt = stmt.where(or_(Job.code.ilike(like(q)), ParentRequest.contact_name.ilike(like(q)),
                              Neighborhood.name.ilike(like(q))))
    if sub_city_id:
        stmt = stmt.where(Neighborhood.sub_city_id == sub_city_id)
    return paginate(db, stmt, page, admin_request)


@router.get("/requests/{request_id}")
def request_detail(request_id: int, db: Session = Depends(get_db), user: User = Depends(admin_user)):
    req = db.get(ParentRequest, request_id)
    if not req:
        raise HTTPException(404, "Request not found")
    audit(db, f"user:{user.id}", "request.viewed", "parent_request", req.id)
    db.commit()
    return {**admin_request(req), "applications": [admin_application(a) for a in req.job.applications]}


@router.post("/requests/{request_id}/approve")
def approve_request(request_id: int, db: Session = Depends(get_db), user: User = Depends(admin_user)):
    return admin_request(workflow.review_request(db, admin_actor(user), request_id, True))


@router.post("/requests/{request_id}/reject")
def reject_request(request_id: int, body: TextIn, db: Session = Depends(get_db),
                   user: User = Depends(admin_user)):
    return admin_request(workflow.review_request(db, admin_actor(user), request_id, False, body.text))


@router.get("/applications")
def applications(status: str = "", q: str = "", page: int = 1, db: Session = Depends(get_db)):
    stmt = (select(TeacherApplication).join(Job, Job.id == TeacherApplication.job_id)
            .join(TeacherProfile, TeacherProfile.id == TeacherApplication.teacher_id)
            .join(User, User.id == TeacherProfile.user_id).order_by(TeacherApplication.id.desc()))
    if status:
        stmt = stmt.where(TeacherApplication.status.in_(parse(ApplicationStatus, status)))
    if q:
        stmt = stmt.where(or_(Job.code.ilike(like(q)), User.full_name.ilike(like(q)),
                              TeacherProfile.subjects.ilike(like(q))))
    return paginate(db, stmt, page, admin_application)


@router.get("/applications/{application_id}")
def application_detail(application_id: int, db: Session = Depends(get_db)):
    app = db.get(TeacherApplication, application_id)
    if not app:
        raise HTTPException(404, "Application not found")
    return admin_application(app)


@router.post("/applications/{application_id}/approve")
def approve_app(application_id: int, db: Session = Depends(get_db), user: User = Depends(admin_user)):
    return admin_application(workflow.approve_application(db, admin_actor(user), application_id))


@router.post("/applications/{application_id}/reject")
def reject_app(application_id: int, body: TextIn, db: Session = Depends(get_db),
               user: User = Depends(admin_user)):
    return admin_application(workflow.reject_application(db, admin_actor(user), application_id, body.text))


@router.post("/applications/{application_id}/request-info")
def info(application_id: int, body: TextIn, db: Session = Depends(get_db), user: User = Depends(admin_user)):
    return admin_application(workflow.request_info(db, admin_actor(user), application_id, body.text))


@router.post("/applications/{application_id}/release-bank")
def release(application_id: int, db: Session = Depends(get_db), user: User = Depends(admin_user)):
    return admin_application(workflow.release_bank_details(db, admin_actor(user), application_id))


@router.get("/teachers/{teacher_id}/{kind}")
def teacher_file(teacher_id: int, kind: str, db: Session = Depends(get_db)):
    t = db.get(TeacherProfile, teacher_id)
    name = {"photo": t.photo_file, "cv": t.cv_file}.get(kind) if t else None
    if not name:
        raise HTTPException(404, "File not found")
    return FileResponse(files.path_of(name), filename=f"teacher-{teacher_id}-{kind}{name[name.rfind('.'):]}")


@router.get("/payments")
def payments(status: str = "", q: str = "", page: int = 1, db: Session = Depends(get_db)):
    stmt = (select(PaymentRecord).join(TeacherApplication).join(Job, Job.id == TeacherApplication.job_id)
            .join(TeacherProfile, TeacherProfile.id == TeacherApplication.teacher_id)
            .join(User, User.id == TeacherProfile.user_id).order_by(PaymentRecord.id.desc()))
    if status:
        stmt = stmt.where(PaymentRecord.status.in_(parse(PaymentStatus, status)))
    if q:
        stmt = stmt.where(or_(Job.code.ilike(like(q)), User.full_name.ilike(like(q)),
                              PaymentRecord.transaction_ref.ilike(like(q))))
    return paginate(db, stmt, page, admin_payment)


@router.get("/payments/{payment_id}/screenshot")
def screenshot(payment_id: int, db: Session = Depends(get_db)):
    pay = db.get(PaymentRecord, payment_id)
    if not pay:
        raise HTTPException(404, "Payment not found")
    return FileResponse(files.path_of(pay.screenshot_file), media_type="image/jpeg",
                        headers={"Cache-Control": "no-store"})


@router.post("/payments/{payment_id}/verify")
def verify(payment_id: int, body: VerifyIn, db: Session = Depends(get_db), user: User = Depends(admin_user)):
    if not body.confirmed_in_bank_record:
        raise HTTPException(422, "Confirm that you found the money in the bank record")
    return admin_payment(workflow.verify_payment(db, admin_actor(user), payment_id, body.transaction_ref))


@router.post("/payments/{payment_id}/reject")
def reject_pay(payment_id: int, body: TextIn, db: Session = Depends(get_db), user: User = Depends(admin_user)):
    return admin_payment(workflow.reject_payment(db, admin_actor(user), payment_id, body.text))


@router.get("/jobs")
def jobs(status: str = "", q: str = "", page: int = 1, db: Session = Depends(get_db)):
    stmt = select(Job).join(ParentRequest, ParentRequest.job_id == Job.id).order_by(Job.id.desc())
    if status:
        stmt = stmt.where(Job.status.in_(parse(JobStatus, status)))
    if q:
        stmt = stmt.where(or_(Job.code.ilike(like(q)), cast(Job.hourly_rate, String).ilike(like(q)),
                              ParentRequest.contact_name.ilike(like(q))))

    def view(j: Job):
        assigned = next((a for a in j.applications if a.id == j.assigned_application_id), None)
        return {**admin_request(j.request),
                "teacher_name": assigned.teacher.user.full_name if assigned else None,
                "applications_count": len(j.applications)}

    return paginate(db, stmt, page, view)


@router.post("/jobs/{job_id}/cancel")
def cancel(job_id: int, body: TextIn, db: Session = Depends(get_db), user: User = Depends(admin_user)):
    workflow.cancel_job(db, admin_actor(user), job_id, body.text)
    return {"ok": True}


@router.post("/jobs/{job_id}/close")
def close(job_id: int, db: Session = Depends(get_db), user: User = Depends(admin_user)):
    workflow.close_job(db, admin_actor(user), job_id)
    return {"ok": True}


# ----- locations

@router.get("/locations")
def all_locations(db: Session = Depends(get_db)):
    cities = db.scalars(select(SubCity).order_by(SubCity.name))
    return [{"id": c.id, "name": c.name, "is_active": c.is_active,
             "neighborhoods": [{"id": n.id, "name": n.name, "is_active": n.is_active}
                               for n in c.neighborhoods]} for c in cities]


def commit_unique(db: Session):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "That name already exists")


@router.post("/sub-cities", status_code=201)
def add_city(body: NameIn, db: Session = Depends(get_db), user: User = Depends(admin_user)):
    db.add(SubCity(name=body.name, is_active=body.is_active))
    audit(db, f"user:{user.id}", "location.sub_city_added", "sub_city", name=body.name)
    commit_unique(db)
    return {"ok": True}


@router.put("/sub-cities/{city_id}")
def edit_city(city_id: int, body: NameIn, db: Session = Depends(get_db), user: User = Depends(admin_user)):
    city = db.get(SubCity, city_id)
    if not city:
        raise HTTPException(404, "Sub-city not found")
    city.name, city.is_active = body.name, body.is_active
    audit(db, f"user:{user.id}", "location.sub_city_updated", "sub_city", city_id, name=body.name)
    commit_unique(db)
    return {"ok": True}


@router.post("/sub-cities/{city_id}/neighborhoods", status_code=201)
def add_hoods(city_id: int, body: BulkNamesIn, db: Session = Depends(get_db),
              user: User = Depends(admin_user)):
    city = db.get(SubCity, city_id)
    if not city:
        raise HTTPException(404, "Sub-city not found")
    existing = {n.name.lower() for n in city.neighborhoods}
    added = 0
    for name in (" ".join(x.split()) for x in body.names.splitlines()):
        if 2 <= len(name) <= 100 and name.lower() not in existing:
            db.add(Neighborhood(sub_city_id=city.id, name=name))
            existing.add(name.lower())
            added += 1
    audit(db, f"user:{user.id}", "location.neighborhoods_added", "sub_city", city_id, count=added)
    commit_unique(db)
    return {"added": added}


@router.put("/neighborhoods/{hood_id}")
def edit_hood(hood_id: int, body: NameIn, db: Session = Depends(get_db), user: User = Depends(admin_user)):
    hood = db.get(Neighborhood, hood_id)
    if not hood:
        raise HTTPException(404, "Neighborhood not found")
    hood.name, hood.is_active = body.name, body.is_active
    audit(db, f"user:{user.id}", "location.neighborhood_updated", "neighborhood", hood_id, name=body.name)
    commit_unique(db)
    return {"ok": True}


# ----- bank accounts

def bank_view(b: BankAccount) -> dict:
    return {"id": b.id, "bank_name": b.bank_name, "holder_name": b.holder_name,
            "account_number": b.account_number, "instructions": b.instructions, "is_active": b.is_active}


@router.get("/bank-accounts")
def banks(db: Session = Depends(get_db)):
    return [bank_view(b) for b in db.scalars(select(BankAccount).order_by(BankAccount.id))]


def save_bank(db: Session, user: User, account: BankAccount, body: BankIn) -> dict:
    if body.is_active:
        for other in db.scalars(select(BankAccount).where(BankAccount.is_active)):
            other.is_active = False
        db.flush()
    for k, v in body.model_dump().items():
        setattr(account, k, v)
    db.add(account)
    db.flush()
    audit(db, f"user:{user.id}", "bank.saved", "bank_account", account.id, active=account.is_active)
    db.commit()
    return bank_view(account)


@router.post("/bank-accounts", status_code=201)
def add_bank(body: BankIn, db: Session = Depends(get_db), user: User = Depends(admin_user)):
    return save_bank(db, user, BankAccount(), body)


@router.put("/bank-accounts/{bank_id}")
def edit_bank(bank_id: int, body: BankIn, db: Session = Depends(get_db), user: User = Depends(admin_user)):
    account = db.get(BankAccount, bank_id)
    if not account:
        raise HTTPException(404, "Account not found")
    if db.scalar(select(TeacherApplication.id).where(TeacherApplication.bank_account_id == bank_id).limit(1)):
        old = (account.bank_name, account.holder_name, account.account_number.replace(" ", ""))
        new = (body.bank_name, body.holder_name, body.account_number.replace(" ", ""))
        if old != new:
            raise HTTPException(409, "Teachers were already given this account. Add a new one instead, "
                                     "so payment history stays accurate.")
    return save_bank(db, user, account, body)


# ----- telegram, audit, settings

@router.get("/telegram")
def telegram_status(db: Session = Depends(get_db)):
    s = get_settings()
    counts = dict(db.execute(select(TelegramNotification.status, func.count())
                             .group_by(TelegramNotification.status)).all())
    failures = db.scalars(select(TelegramNotification)
                          .where(TelegramNotification.status == NotificationStatus.FAILED)
                          .order_by(TelegramNotification.id.desc()).limit(20))
    return {"configured": {"bot_token": bool(s.telegram_bot_token), "bot_username": bool(s.telegram_bot_username),
                           "channel_id": bool(s.telegram_channel_id), "admin_group_id": bool(s.telegram_admin_group_id),
                           "webhook_secret": bool(s.telegram_webhook_secret), "webhook_url": bool(s.telegram_webhook_url),
                           "admin_ids": bool(s.admin_ids)},
            "queue": {k.value: v for k, v in counts.items()},
            "failures": [{"id": f.id, "kind": f.kind, "attempts": f.attempts, "error": f.last_error,
                          "created_at": f.created_at} for f in failures]}


@router.post("/telegram/retry-failed")
def retry(db: Session = Depends(get_db), user: User = Depends(admin_user)):
    rows = db.scalars(select(TelegramNotification)
                      .where(TelegramNotification.status == NotificationStatus.FAILED)).all()
    for r in rows:
        r.status, r.attempts, r.next_attempt_at = NotificationStatus.PENDING, 0, func.now()
    audit(db, f"user:{user.id}", "telegram.retry_failed", "telegram_notification", count=len(rows))
    db.commit()
    return {"requeued": len(rows)}


@router.get("/audit-logs")
def audit_logs(q: str = "", page: int = 1, db: Session = Depends(get_db)):
    stmt = select(AuditLog).order_by(AuditLog.id.desc())
    if q:
        stmt = stmt.where(or_(AuditLog.action.ilike(like(q)), AuditLog.actor.ilike(like(q))))
    return paginate(db, stmt, page, lambda a: {"id": a.id, "actor": a.actor, "action": a.action,
                                               "entity": a.entity, "entity_id": a.entity_id,
                                               "details": a.details, "created_at": a.created_at})


@router.get("/settings")
def get_admin_settings(db: Session = Depends(get_db)):
    values = {r.key: r.value for r in db.scalars(select(AdminSetting))}
    return {"platform_name": values.get("platform_name", ""), "support_phone": values.get("support_phone", "")}


@router.put("/settings")
def put_settings(body: SettingsIn, db: Session = Depends(get_db), user: User = Depends(admin_user)):
    for k, v in body.model_dump().items():
        db.merge(AdminSetting(key=k, value=v))
    audit(db, f"user:{user.id}", "settings.updated", "admin_settings")
    db.commit()
    return body

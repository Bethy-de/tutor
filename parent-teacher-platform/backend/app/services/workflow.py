"""Every status change lives here. API and bot both call these functions.

Each function locks the job row, re-reads current state, validates the transition,
writes audit + outbox rows and commits. A stale button press therefore does nothing.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import normalize_phone
from app.models import (
    ApplicationStatus as A, BankAccount, Job, JobStatus as J, Neighborhood, ParentProfile,
    ParentRequest, PaymentRecord, PaymentStatus as P, RequestStatus as R, Role, TeacherApplication,
    User,
)
from app.services import commission, files
from app.services.errors import Conflict, DomainError, Forbidden, NotFound
from app.services.notify import audit, enqueue

# Allowed transitions. Anything not listed is refused.
JOB_MOVES = {
    J.PENDING: {J.PUBLISHED, J.CANCELLED},
    J.PUBLISHED: {J.APPLICATION_IN_PROGRESS, J.CANCELLED},
    J.APPLICATION_IN_PROGRESS: {J.PUBLISHED, J.PAYMENT_PENDING, J.CANCELLED},
    J.PAYMENT_PENDING: {J.PUBLISHED, J.ASSIGNED, J.CANCELLED},
    J.ASSIGNED: {J.CLOSED},
    J.CLOSED: set(),
    J.CANCELLED: set(),
}
APP_MOVES = {
    A.PENDING_ADMIN_APPROVAL: {A.APPROVED, A.REJECTED},
    A.APPROVED: {A.PAYMENT_PENDING, A.REJECTED},
    A.PAYMENT_PENDING: {A.PAYMENT_SUBMITTED, A.REJECTED},
    A.PAYMENT_SUBMITTED: {A.PAYMENT_VERIFIED, A.PAYMENT_PENDING},
    A.PAYMENT_VERIFIED: set(),
    A.REJECTED: set(),
}
OPEN_FOR_APPLICATIONS = {J.PUBLISHED, J.APPLICATION_IN_PROGRESS, J.PAYMENT_PENDING}


@dataclass(frozen=True)
class Actor:
    """An administrator who has already been authenticated (web session or verified Telegram id)."""

    label: str
    is_admin: bool


def admin_actor(user: User) -> Actor:
    return Actor(f"user:{user.id}", user.role == Role.ADMIN and user.is_active)


def _require_admin(actor: Actor) -> None:
    if not actor.is_admin:
        raise Forbidden("Administrator permission required")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _move_job(job: Job, to: J) -> None:
    if to not in JOB_MOVES[job.status]:
        raise Conflict(f"Job cannot move from {job.status.value} to {to.value}")
    job.status = to


def _move_app(app: TeacherApplication, to: A) -> None:
    if to not in APP_MOVES[app.status]:
        raise Conflict(f"Application cannot move from {app.status.value} to {to.value}")
    app.status = to


def _lock_job(db: Session, job_id: int) -> Job:
    job = db.scalar(select(Job).where(Job.id == job_id).with_for_update()
                    .execution_options(populate_existing=True))
    if not job:
        raise NotFound("Job not found")
    return job


def _lock_application(db: Session, application_id: int) -> tuple[Job, TeacherApplication]:
    job_id = db.scalar(select(TeacherApplication.job_id).where(TeacherApplication.id == application_id))
    if job_id is None:
        raise NotFound("Application not found")
    job = _lock_job(db, job_id)  # always job first, so concurrent actions cannot deadlock
    app = db.get(TeacherApplication, application_id, populate_existing=True, with_for_update=True)
    return job, app


# ---------------------------------------------------------------- parent requests

def create_request(db: Session, user: User, *, full_name: str, phone: str, children: int, days_per_week: int,
                   hours_per_day: Decimal, hourly_rate: Decimal, neighborhood_id: int, latitude: float,
                   longitude: float, idempotency_key: str | None = None) -> ParentRequest:
    if user.role != Role.PARENT:
        raise Forbidden("Only parents can request a teacher")
    full_name = " ".join(full_name.split())
    if not 3 <= len(full_name) <= 120:
        raise DomainError("Enter your full name")
    try:
        phone = normalize_phone(phone)
    except ValueError as e:
        raise DomainError(str(e))
    hours, rate = Decimal(str(hours_per_day)), Decimal(str(hourly_rate))
    if not 1 <= children <= 10:
        raise DomainError("Number of children must be between 1 and 10")
    if not 1 <= days_per_week <= 7:
        raise DomainError("Days per week must be between 1 and 7")
    if not Decimal("0.5") <= hours <= 8 or (hours * 2) % 1 != 0:
        raise DomainError("Hours per day must be 0.5 to 8, in half-hour steps")
    if not 50 <= rate <= 10000:
        raise DomainError("Hourly payment must be between 50 and 10,000 ETB")
    if not (8.8 <= latitude <= 9.15 and 38.6 <= longitude <= 38.95):
        raise DomainError("The home location must be inside Addis Ababa")
    hood = db.get(Neighborhood, neighborhood_id)
    if not hood or not hood.is_active or not hood.sub_city.is_active:
        raise DomainError("Choose a valid neighborhood")

    # Serialise submissions per parent so double clicks cannot create two jobs.
    profile = db.scalar(select(ParentProfile).where(ParentProfile.user_id == user.id).with_for_update())
    if not profile:
        profile = ParentProfile(user_id=user.id)
        db.add(profile)
        db.flush()
    if idempotency_key:
        existing = db.scalar(select(ParentRequest).where(ParentRequest.parent_id == profile.id,
                                                         ParentRequest.idempotency_key == idempotency_key))
        if existing:
            return existing
    pending = db.scalar(select(func.count()).select_from(ParentRequest).where(
        ParentRequest.parent_id == profile.id, ParentRequest.status == R.PENDING_ADMIN_APPROVAL))
    if pending >= 3:
        raise Conflict("You already have 3 requests waiting for review")

    calc = commission.calculate(rate, hours, days_per_week)
    job = Job(status=J.PENDING, hourly_rate=rate, hours_per_day=hours, days_per_week=days_per_week,
              weeks=calc.weeks, commission_percent=calc.commission_percent,
              monthly_payment=calc.monthly_payment, commission_amount=calc.commission_amount,
              teacher_amount=calc.teacher_amount)
    db.add(job)
    db.flush()
    job.code = f"TUT-{job.id:05d}"
    req = ParentRequest(job_id=job.id, parent_id=profile.id, neighborhood_id=hood.id,
                        contact_name=full_name, contact_phone=phone, children=children,
                        latitude_enc=repr(float(latitude)), longitude_enc=repr(float(longitude)),
                        idempotency_key=idempotency_key)
    db.add(req)
    db.flush()
    enqueue(db, "admin_new_request", req.id)
    enqueue(db, "parent_received", req.id)
    audit(db, f"user:{user.id}", "request.created", "parent_request", req.id, job=job.code)
    db.commit()
    return req


def review_request(db: Session, actor: Actor, request_id: int, approve: bool,
                   reason: str | None = None) -> ParentRequest:
    _require_admin(actor)
    job_id = db.scalar(select(ParentRequest.job_id).where(ParentRequest.id == request_id))
    if job_id is None:
        raise NotFound("Request not found")
    job = _lock_job(db, job_id)
    req = db.get(ParentRequest, request_id, populate_existing=True)
    if req.status != R.PENDING_ADMIN_APPROVAL:
        raise Conflict(f"This request was already handled ({req.status.value})")
    req.reviewed_at = _now()
    if approve:
        # The job opens now; the request becomes PUBLISHED once the channel post succeeds.
        req.status = R.APPROVED
        _move_job(job, J.PUBLISHED)
        job.published_at = _now()
        enqueue(db, "channel_post", job.id)
        enqueue(db, "parent_approved", req.id)
    else:
        req.status = R.REJECTED
        req.rejection_reason = (reason or "").strip()[:1000] or None
        _move_job(job, J.CANCELLED)
        enqueue(db, "parent_rejected", req.id)
    audit(db, actor.label, "request.approved" if approve else "request.rejected", "parent_request", req.id,
          job=job.code)
    db.commit()
    return req


# ---------------------------------------------------------------- applications

def apply_for_job(db: Session, user: User, job_id: int, cover_note: str | None = None) -> TeacherApplication:
    if user.role != Role.TEACHER or not user.is_active:
        raise Forbidden("Only active teachers can apply")
    profile = user.teacher_profile
    if not profile:
        raise DomainError("Complete your teacher profile before applying")
    job = _lock_job(db, job_id)
    if job.status not in OPEN_FOR_APPLICATIONS:
        raise Conflict("This job is no longer accepting applications")
    if db.scalar(select(TeacherApplication.id).where(TeacherApplication.job_id == job.id,
                                                     TeacherApplication.teacher_id == profile.id)):
        raise Conflict("You have already applied for this job")
    app = TeacherApplication(job_id=job.id, teacher_id=profile.id, commission_amount=job.commission_amount,
                             cover_note=(cover_note or "").strip()[:1000] or None)
    db.add(app)
    db.flush()
    enqueue(db, "admin_new_application", app.id)
    audit(db, f"user:{user.id}", "application.created", "teacher_application", app.id, job=job.code)
    db.commit()
    return app


def approve_application(db: Session, actor: Actor, application_id: int) -> TeacherApplication:
    _require_admin(actor)
    job, app = _lock_application(db, application_id)
    if app.status != A.PENDING_ADMIN_APPROVAL:
        raise Conflict(f"This application was already handled ({app.status.value})")
    if job.status != J.PUBLISHED:
        raise Conflict("Another teacher currently holds this job, or it is no longer open")
    if job.request.status not in (R.APPROVED, R.PUBLISHED):
        raise Conflict("The parent request is not approved")
    if not app.teacher.user.is_active:
        raise Conflict("This teacher account is disabled")
    _move_app(app, A.APPROVED)
    app.approved_at = _now()
    _move_job(job, J.APPLICATION_IN_PROGRESS)
    enqueue(db, "teacher_approved", app.id)
    enqueue(db, "admin_bank_release", app.id)
    audit(db, actor.label, "application.approved", "teacher_application", app.id, job=job.code)
    db.commit()
    return app


def reject_application(db: Session, actor: Actor, application_id: int,
                       reason: str | None = None) -> TeacherApplication:
    """Also used to refuse bank release, or to withdraw a teacher who has not paid."""
    _require_admin(actor)
    job, app = _lock_application(db, application_id)
    if app.status == A.PAYMENT_SUBMITTED:
        raise Conflict("Review the submitted payment first")
    held = app.status in (A.APPROVED, A.PAYMENT_PENDING)
    _move_app(app, A.REJECTED)
    app.rejection_reason = (reason or "").strip()[:1000] or None
    if held:
        _move_job(job, J.PUBLISHED)
    enqueue(db, "teacher_rejected", app.id)
    audit(db, actor.label, "application.rejected", "teacher_application", app.id, job=job.code)
    db.commit()
    return app


def request_info(db: Session, actor: Actor, application_id: int, question: str) -> TeacherApplication:
    _require_admin(actor)
    _, app = _lock_application(db, application_id)
    if app.status != A.PENDING_ADMIN_APPROVAL:
        raise Conflict("Information can only be requested while the application is pending")
    if not question.strip():
        raise DomainError("Write what information you need")
    app.info_request, app.info_response = question.strip()[:1000], None
    enqueue(db, "teacher_info_request", app.id)
    audit(db, actor.label, "application.info_requested", "teacher_application", app.id)
    db.commit()
    return app


def answer_info(db: Session, user: User, application_id: int, answer: str) -> TeacherApplication:
    _, app = _lock_application(db, application_id)
    if app.teacher.user_id != user.id:
        raise NotFound("Application not found")
    if app.status != A.PENDING_ADMIN_APPROVAL or not app.info_request:
        raise Conflict("No information is being requested for this application")
    if not answer.strip():
        raise DomainError("Write your answer")
    app.info_response = answer.strip()[:2000]
    enqueue(db, "admin_info_answer", app.id)
    audit(db, f"user:{user.id}", "application.info_answered", "teacher_application", app.id)
    db.commit()
    return app


def release_bank_details(db: Session, actor: Actor, application_id: int) -> TeacherApplication:
    _require_admin(actor)
    job, app = _lock_application(db, application_id)
    if app.status != A.APPROVED:
        raise Conflict(f"Bank details cannot be released while the application is {app.status.value}")
    account = db.scalar(select(BankAccount).where(BankAccount.is_active))
    if not account:
        raise Conflict("Add and activate a bank account in Bank Account Management first")
    _move_app(app, A.PAYMENT_PENDING)
    _move_job(job, J.PAYMENT_PENDING)
    app.bank_account_id, app.bank_released_at = account.id, _now()
    enqueue(db, "teacher_bank_details", app.id)
    audit(db, actor.label, "bank.released", "teacher_application", app.id, bank_account_id=account.id)
    db.commit()
    return app


# ---------------------------------------------------------------- payments

def submit_payment(db: Session, user: User, application_id: int, image: bytes) -> PaymentRecord:
    job, app = _lock_application(db, application_id)
    if app.teacher.user_id != user.id:
        raise NotFound("Application not found")
    if app.status != A.PAYMENT_PENDING:
        raise Conflict("A payment screenshot is not expected for this application right now")
    name, digest = files.save_image(image)
    reused = db.scalar(select(PaymentRecord.id).where(PaymentRecord.screenshot_sha256 == digest).limit(1))
    if reused:
        files.path_of(name).unlink(missing_ok=True)
        raise Conflict("This screenshot has already been submitted. Upload the receipt for this payment.")
    pay = PaymentRecord(application_id=app.id, hourly_rate=job.hourly_rate, hours_per_day=job.hours_per_day,
                        days_per_week=job.days_per_week, weeks=job.weeks,
                        commission_percent=job.commission_percent, monthly_payment=job.monthly_payment,
                        expected_amount=app.commission_amount, screenshot_file=name, screenshot_sha256=digest)
    db.add(pay)
    _move_app(app, A.PAYMENT_SUBMITTED)
    db.flush()
    enqueue(db, "admin_payment", pay.id)
    enqueue(db, "teacher_payment_received", pay.id)
    audit(db, f"user:{user.id}", "payment.submitted", "payment_record", pay.id, job=job.code)
    db.commit()
    return pay


def _lock_payment(db: Session, payment_id: int):
    app_id = db.scalar(select(PaymentRecord.application_id).where(PaymentRecord.id == payment_id))
    if app_id is None:
        raise NotFound("Payment not found")
    job, app = _lock_application(db, app_id)
    pay = db.get(PaymentRecord, payment_id, populate_existing=True, with_for_update=True)
    if pay.status != P.SUBMITTED:
        raise Conflict(f"This payment was already processed ({pay.status.value})")
    return job, app, pay


def reject_payment(db: Session, actor: Actor, payment_id: int, reason: str) -> PaymentRecord:
    _require_admin(actor)
    job, app, pay = _lock_payment(db, payment_id)
    if not (reason or "").strip():
        raise DomainError("Give the teacher a reason")
    pay.status, pay.rejection_reason = P.REJECTED, reason.strip()[:1000]
    pay.reviewed_by, pay.reviewed_at = actor.label, _now()
    _move_app(app, A.PAYMENT_PENDING)
    enqueue(db, "teacher_payment_rejected", pay.id)
    audit(db, actor.label, "payment.rejected", "payment_record", pay.id, job=job.code)
    db.commit()
    return pay


def verify_payment(db: Session, actor: Actor, payment_id: int, transaction_ref: str) -> PaymentRecord:
    """Verify, assign the job, and queue the contact release, all in one transaction.

    transaction_ref is what the admin read in the bank's own record, not from the screenshot alone.
    """
    _require_admin(actor)
    job, app, pay = _lock_payment(db, payment_id)
    ref = "".join((transaction_ref or "").split()).upper()
    if not 6 <= len(ref) <= 80:
        raise DomainError("Enter the transaction reference from your bank record (at least 6 characters)")
    if db.scalar(select(PaymentRecord.id).where(PaymentRecord.transaction_ref == ref,
                                                PaymentRecord.status == P.VERIFIED)):
        raise Conflict("That bank transaction has already been used to verify another payment")
    # All four release conditions, re-checked at the moment of release.
    if job.request.status not in (R.APPROVED, R.PUBLISHED):
        raise Conflict("The parent request is not approved")
    if not app.approved_at or app.status != A.PAYMENT_SUBMITTED:
        raise Conflict("The teacher application is not approved")
    if not app.bank_released_at:
        raise Conflict("Bank details were never released for this application")
    if job.assigned_application_id:
        raise Conflict("This job is already assigned")
    if not app.teacher.user.is_active:
        raise Conflict("This teacher account is disabled")

    pay.status, pay.transaction_ref = P.VERIFIED, ref
    pay.reviewed_by, pay.reviewed_at = actor.label, _now()
    _move_app(app, A.PAYMENT_VERIFIED)
    _move_job(job, J.ASSIGNED)
    job.assigned_application_id, job.assigned_at = app.id, _now()
    others = db.scalars(select(TeacherApplication).where(
        TeacherApplication.job_id == job.id, TeacherApplication.id != app.id,
        TeacherApplication.status == A.PENDING_ADMIN_APPROVAL)).all()
    for other in others:
        _move_app(other, A.REJECTED)
        other.rejection_reason = "The job was assigned to another teacher"
        enqueue(db, "teacher_rejected", other.id)
    enqueue(db, "teacher_contact_release", app.id)
    enqueue(db, "parent_assigned", app.id)
    enqueue(db, "channel_close", job.id)
    audit(db, actor.label, "payment.verified", "payment_record", pay.id, job=job.code, transaction_ref=ref)
    audit(db, actor.label, "job.assigned", "job", job.id, application_id=app.id)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise Conflict("This payment conflicts with one already processed")
    return pay


# ---------------------------------------------------------------- job closure

def cancel_job(db: Session, actor: Actor, job_id: int, reason: str | None = None) -> Job:
    _require_admin(actor)
    job = _lock_job(db, job_id)
    if job.request.status == R.PENDING_ADMIN_APPROVAL:
        raise Conflict("Approve or reject the pending request instead")
    live = [a for a in db.scalars(select(TeacherApplication).where(TeacherApplication.job_id == job.id))
            if a.status != A.REJECTED]
    if any(a.status == A.PAYMENT_SUBMITTED for a in live):
        raise Conflict("Review the submitted payment before cancelling (the teacher may need a refund)")
    _move_job(job, J.CANCELLED)
    for a in live:
        _move_app(a, A.REJECTED)
        a.rejection_reason = "The job was cancelled"
        enqueue(db, "teacher_rejected", a.id)
    enqueue(db, "channel_close", job.id)
    audit(db, actor.label, "job.cancelled", "job", job.id, reason=(reason or "")[:500])
    db.commit()
    return job


def close_job(db: Session, actor: Actor, job_id: int) -> Job:
    _require_admin(actor)
    job = _lock_job(db, job_id)
    _move_job(job, J.CLOSED)
    audit(db, actor.label, "job.closed", "job", job.id)
    db.commit()
    return job

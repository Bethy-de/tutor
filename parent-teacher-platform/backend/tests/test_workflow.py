from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select, text

from app.database.session import SessionLocal
from app.models import (
    ApplicationStatus as A, Job, JobStatus as J, PaymentStatus as P, RequestStatus as R, Role,
    TeacherApplication, TelegramNotification, User,
)
from app.services import workflow
from app.services.errors import Conflict, DomainError, Forbidden, NotFound
from tests.conftest import ADMIN, make_job, make_teacher, make_user, png, request_data, to_payment_submitted


def queued(db, kind):
    return db.scalars(select(TelegramNotification).where(TelegramNotification.kind == kind)).all()


def test_request_creates_pending_job_with_code_and_stored_calculation(db, world):
    _, req = make_job(db, world, publish=False)
    job = req.job
    assert req.status == R.PENDING_ADMIN_APPROVAL and job.status == J.PENDING and job.code == "TUT-00001"
    assert (job.monthly_payment, job.commission_amount, job.teacher_amount) == (12000, 6000, 6000)
    assert queued(db, "admin_new_request")


def test_gps_and_phone_are_encrypted_at_rest(db, world):
    make_job(db, world)
    raw = db.execute(text("SELECT contact_phone, latitude_enc FROM parent_requests")).one()
    assert "911223344" not in raw[0] and "9.0012345" not in raw[1]


def test_duplicate_submission_returns_the_same_request(db, world):
    parent = make_user(db, Role.PARENT)
    data = request_data(world["hood"], idempotency_key="same-key-123")
    assert workflow.create_request(db, parent, **data).id == workflow.create_request(db, parent, **data).id


def test_location_outside_addis_is_refused(db, world):
    parent = make_user(db, Role.PARENT)
    with pytest.raises(DomainError):
        workflow.create_request(db, parent, **request_data(world["hood"], latitude=51.5, longitude=0.1))


def test_rejected_request_is_never_published(db, world):
    _, req = make_job(db, world, publish=False)
    workflow.review_request(db, ADMIN, req.id, False, "Fake number")
    assert req.status == R.REJECTED and req.job.status == J.CANCELLED
    assert not queued(db, "channel_post")
    with pytest.raises(Conflict):
        workflow.review_request(db, ADMIN, req.id, True)


def test_non_admin_cannot_approve_anything(db, world):
    req, _, app_, pay = to_payment_submitted(db, world)
    nobody = workflow.Actor("tg:1", False)
    for call in (
        lambda: workflow.review_request(db, nobody, req.id, True),
        lambda: workflow.approve_application(db, nobody, app_.id),
        lambda: workflow.release_bank_details(db, nobody, app_.id),
        lambda: workflow.verify_payment(db, nobody, pay.id, "FT123456"),
        lambda: workflow.reject_payment(db, nobody, pay.id, "no"),
    ):
        with pytest.raises(Forbidden):
            call()


def test_cannot_apply_twice_or_before_publication(db, world):
    _, req = make_job(db, world, publish=False)
    teacher = make_teacher(db)
    with pytest.raises(Conflict):
        workflow.apply_for_job(db, teacher, req.job_id)
    db.rollback()
    workflow.review_request(db, ADMIN, req.id, True)
    workflow.apply_for_job(db, teacher, req.job_id)
    with pytest.raises(Conflict):
        workflow.apply_for_job(db, teacher, req.job_id)


def test_only_one_teacher_can_hold_a_job(db, world):
    _, req = make_job(db, world)
    first = workflow.apply_for_job(db, make_teacher(db), req.job_id)
    second = workflow.apply_for_job(db, make_teacher(db), req.job_id)
    workflow.approve_application(db, ADMIN, first.id)
    with pytest.raises(Conflict):
        workflow.approve_application(db, ADMIN, second.id)
    db.rollback()
    # Refusing the bank release reopens the job for the next applicant.
    workflow.reject_application(db, ADMIN, first.id, "Did not answer")
    assert db.get(Job, req.job_id, populate_existing=True).status == J.PUBLISHED
    workflow.approve_application(db, ADMIN, second.id)


def test_payment_cannot_be_uploaded_before_bank_release_or_by_someone_else(db, world):
    _, req = make_job(db, world)
    teacher, stranger = make_teacher(db), make_teacher(db)
    app_ = workflow.apply_for_job(db, teacher, req.job_id)
    with pytest.raises(Conflict):
        workflow.submit_payment(db, teacher, app_.id, png())
    db.rollback()
    workflow.approve_application(db, ADMIN, app_.id)
    workflow.release_bank_details(db, ADMIN, app_.id)
    with pytest.raises(NotFound):
        workflow.submit_payment(db, stranger, app_.id, png())
    db.rollback()
    with pytest.raises(DomainError):
        workflow.submit_payment(db, teacher, app_.id, b"<script>not an image</script>")


def test_rejected_payment_allows_a_new_screenshot_but_not_the_same_one(db, world):
    _, req = make_job(db, world)
    teacher = make_teacher(db)
    app_ = workflow.apply_for_job(db, teacher, req.job_id)
    workflow.approve_application(db, ADMIN, app_.id)
    workflow.release_bank_details(db, ADMIN, app_.id)
    shot = png()
    pay = workflow.submit_payment(db, teacher, app_.id, shot)
    workflow.reject_payment(db, ADMIN, pay.id, "Amount not received")
    assert app_.status == A.PAYMENT_PENDING
    with pytest.raises(Conflict):
        workflow.submit_payment(db, teacher, app_.id, shot)
    db.rollback()
    assert workflow.submit_payment(db, teacher, app_.id, png()).status == P.SUBMITTED


def test_verification_assigns_closes_and_queues_private_release(db, world):
    _, req = make_job(db, world)
    winner, other = make_teacher(db), make_teacher(db)
    app_ = workflow.apply_for_job(db, winner, req.job_id)
    waiting = workflow.apply_for_job(db, other, req.job_id)
    workflow.approve_application(db, ADMIN, app_.id)
    workflow.release_bank_details(db, ADMIN, app_.id)
    pay = workflow.submit_payment(db, winner, app_.id, png())
    assert not queued(db, "teacher_contact_release")

    workflow.verify_payment(db, ADMIN, pay.id, "ft 123456")

    job = db.get(Job, req.job_id, populate_existing=True)
    assert job.status == J.ASSIGNED and job.assigned_application_id == app_.id
    assert pay.status == P.VERIFIED and pay.transaction_ref == "FT123456" and pay.expected_amount == 6000
    assert db.get(TeacherApplication, waiting.id, populate_existing=True).status == A.REJECTED
    for kind in ("teacher_contact_release", "parent_assigned", "channel_close"):
        assert len(queued(db, kind)) == 1
    with pytest.raises(Conflict):
        workflow.verify_payment(db, ADMIN, pay.id, "FT999999")
    db.rollback()
    with pytest.raises(Conflict):
        workflow.apply_for_job(db, make_teacher(db), req.job_id)


def test_one_bank_transaction_cannot_verify_two_payments(db, world):
    *_, pay1 = to_payment_submitted(db, world)
    *_, pay2 = to_payment_submitted(db, world)
    workflow.verify_payment(db, ADMIN, pay1.id, "FT555555")
    with pytest.raises(Conflict):
        workflow.verify_payment(db, ADMIN, pay2.id, "ft555555")


def test_disabled_teacher_cannot_be_assigned(db, world):
    _, teacher, _, pay = to_payment_submitted(db, world)
    db.get(User, teacher.id).is_active = False
    db.commit()
    with pytest.raises(Conflict):
        workflow.verify_payment(db, ADMIN, pay.id, "FT123456")


def test_simultaneous_verification_assigns_exactly_once(db, world):
    req, *_, pay = to_payment_submitted(db, world)

    def attempt(ref):
        with SessionLocal() as s:
            try:
                workflow.verify_payment(s, ADMIN, pay.id, ref)
                return True
            except Conflict:
                return False

    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(attempt, [f"FT00000{i}" for i in range(6)]))
    assert results.count(True) == 1
    assert len(queued(db, "teacher_contact_release")) == 1

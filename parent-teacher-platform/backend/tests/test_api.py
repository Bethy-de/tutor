import json

from app.models import Role
from app.services import workflow
from tests.conftest import ADMIN, make_job, make_teacher, make_user, png, request_data, to_payment_submitted

SECRETS = ("911223344", "9.0012345", "38.8012345", "Abebe", "999000111")


def assert_private(response):
    body = json.dumps(response.json())
    for secret in SECRETS:
        assert secret not in body, f"{secret} leaked by {response.url}"


def test_public_endpoints_expose_no_private_data(db, world, client):
    _, req = make_job(db, world)
    c = client()
    for path in ("/api/jobs", f"/api/jobs/{req.job_id}", "/api/locations", "/api/config"):
        r = c.get(path)
        assert r.status_code == 200
        assert_private(r)


def test_roles_are_enforced(db, world, client):
    parent, teacher = make_user(db, Role.PARENT), make_teacher(db)
    assert client().get("/api/admin/overview").status_code == 401
    for user in (parent, teacher):
        assert client(user).get("/api/admin/overview").status_code == 403
        assert client(user).post("/api/admin/payments/1/verify", json={
            "transaction_ref": "FT123456", "confirmed_in_bank_record": True}).status_code == 403
    assert client(teacher).get("/api/parent/requests").status_code == 403
    assert client(parent).get("/api/teacher/applications").status_code == 403
    assert client(make_user(db, Role.ADMIN)).get("/api/admin/overview").status_code == 200


def test_cannot_register_as_admin_and_csrf_header_is_required(world, client):
    body = {"full_name": "Eve Person", "phone": "0911000000", "password": "password123", "role": "ADMIN"}
    assert client().post("/api/auth/register", json=body).status_code == 422
    c = client()
    del c.headers["X-Requested-With"]
    assert c.post("/api/auth/register", json={**body, "role": "PARENT"}).status_code == 403


def test_logout_invalidates_the_token(db, client):
    user = make_user(db, Role.PARENT)
    c = client(user)
    stolen = c.cookies.get("ptm_session")
    c.post("/api/auth/logout")
    c.cookies.set("ptm_session", stolen)
    assert c.get("/api/auth/me").status_code == 401


def test_contact_and_bank_details_unlock_only_at_the_right_step(db, world, client):
    _, req = make_job(db, world)
    teacher, stranger = make_teacher(db), make_teacher(db)
    t, s = client(teacher), client(stranger)
    application = t.post(f"/api/teacher/jobs/{req.job_id}/apply", json={}).json()
    s.post(f"/api/teacher/jobs/{req.job_id}/apply", json={})
    assert application["commission_amount"] == 6000 and application["bank"] is None
    # A teacher cannot influence the fee.
    assert t.post(f"/api/teacher/jobs/{req.job_id}/apply", json={"commission_amount": 1}).status_code == 422

    workflow.approve_application(db, ADMIN, application["id"])
    assert t.get("/api/teacher/applications").json()[0]["bank"] is None
    workflow.release_bank_details(db, ADMIN, application["id"])
    mine = t.get("/api/teacher/applications").json()[0]
    assert mine["bank"]["account_number"] == "999000111" and mine["parent_contact"] is None

    url = f"/api/teacher/applications/{application['id']}/payment"
    files = {"screenshot": ("r.png", png(), "image/png")}
    assert s.post(url, files=files).status_code == 404
    assert t.post(url, files=files).status_code == 201

    admin = client(make_user(db, Role.ADMIN))
    pay = admin.get("/api/admin/payments").json()["items"][0]
    shot = f"/api/admin/payments/{pay['id']}/screenshot"
    assert admin.get(shot).headers["content-type"] == "image/jpeg"
    assert t.get(shot).status_code == 403 and client().get(shot).status_code == 401
    verify = f"/api/admin/payments/{pay['id']}/verify"
    assert admin.post(verify, json={"transaction_ref": "FT123456",
                                    "confirmed_in_bank_record": False}).status_code == 422
    assert admin.post(verify, json={"transaction_ref": "FT123456",
                                    "confirmed_in_bank_record": True}).status_code == 200

    unlocked = t.get("/api/teacher/applications").json()[0]
    assert unlocked["parent_contact"]["phone"] == "+251911223344"
    assert "maps?q=9.0012345" in unlocked["parent_contact"]["maps_url"]
    assert_private(s.get("/api/teacher/applications"))


def test_parent_sees_only_own_requests_and_not_the_internal_reason(db, world, client):
    parent, req = make_job(db, world, publish=False)
    workflow.review_request(db, ADMIN, req.id, False, "INTERNAL-NOTE")
    mine = client(parent).get("/api/parent/requests")
    assert len(mine.json()) == 1 and "INTERNAL-NOTE" not in mine.text
    assert client(make_user(db, Role.PARENT)).get("/api/parent/requests").json() == []


def test_parent_submits_through_the_api(db, world, client):
    c = client(make_user(db, Role.PARENT))
    body = {**request_data(world["hood"]), "idempotency_key": "web-key-0001"}
    r = c.post("/api/parent/requests", json=body)
    assert r.status_code == 201 and r.json()["request_status"] == "PENDING_ADMIN_APPROVAL"
    assert c.post("/api/parent/requests", json={**body, "children": 0}).status_code == 400


def test_teacher_profile_upload(db, client):
    c = client(make_user(db, Role.TEACHER))
    form = dict(age="25", qualification="BSc", institution="AAU", field_of_study="Maths",
                experience="Two years", subjects="Maths", residential_area="Gerji")
    assert c.put("/api/teacher/profile", data=form).status_code == 422  # photo required
    bad = {"photo": ("a.png", b"MZ not an image", "image/png")}
    assert c.put("/api/teacher/profile", data=form, files=bad).status_code == 400
    ok = {"photo": ("a.png", png(), "image/png"), "cv": ("cv.pdf", b"%PDF-1.4 test", "application/pdf")}
    r = c.put("/api/teacher/profile", data=form, files=ok)
    assert r.status_code == 200 and r.json()["has_cv"]


def test_admin_screens_and_management(db, world, client):
    req, *_ = to_payment_submitted(db, world)
    admin = client(make_user(db, Role.ADMIN))
    for path in ("overview", "reports", "requests", "requests?q=TUT&status=PUBLISHED,APPROVED",
                 f"requests/{req.id}", "applications", "payments", "jobs?status=PAYMENT_PENDING", "locations",
                 "bank-accounts", "telegram", "audit-logs", "settings"):
        r = admin.get(f"/api/admin/{path}")
        assert r.status_code == 200, f"{path}: {r.text}"
    assert admin.post(f"/api/admin/sub-cities/{world['city']}/neighborhoods",
                      json={"names": "Japan\nRwanda\nGerji"}).json() == {"added": 2}
    assert admin.post("/api/admin/sub-cities", json={"name": "Bole"}).status_code == 409
    # An account already shown to a teacher cannot be silently rewritten.
    changed = dict(bank_name="Test Bank", holder_name="Someone Else", account_number="111222333",
                   instructions="", is_active=True)
    assert admin.put("/api/admin/bank-accounts/1", json=changed).status_code == 409
    assert admin.post("/api/admin/bank-accounts", json=changed).status_code == 201
    assert [b["is_active"] for b in admin.get("/api/admin/bank-accounts").json()] == [False, True]

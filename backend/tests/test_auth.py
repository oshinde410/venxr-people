"""Login, tokens, forced password change and server-side role enforcement (M0)."""
from app.enums import Role
from app.models import User
from tests.conftest import auth


def login(client, email, password="password123"):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_login_success_and_me(client, org):
    res = login(client, org["emp"].email)
    assert res.status_code == 200
    token = res.json()["access_token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200 and me.json()["email"] == org["emp"].email
    assert "password_hash" not in me.json()


def test_login_wrong_password(client, org):
    assert login(client, org["emp"].email, "wrong").status_code == 401


def test_login_unknown_email_same_message(client, org):
    res = login(client, "nobody@venxr-test.com")
    assert res.status_code == 401 and res.json()["detail"] == "Incorrect email or password"


def test_login_is_case_insensitive(client, org):
    assert login(client, org["emp"].email.upper()).status_code == 200


def test_inactive_user_cannot_login(client, db, org):
    org["emp"].is_active = False
    db.commit()
    assert login(client, org["emp"].email).status_code == 403


def test_login_rate_limited(client, org):
    for _ in range(10):
        login(client, org["emp"].email, "wrong")
    assert login(client, org["emp"].email).status_code == 429


def test_requests_without_token_rejected(client, org):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/attendance/me/today").status_code == 401


def test_tampered_token_rejected(client, org):
    headers = {"Authorization": "Bearer abc.def.ghi"}
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_logout_revokes_token(client, org):
    headers = auth(org["emp"])
    assert client.post("/api/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_must_change_password_blocks_other_endpoints(client, db, org):
    emp = org["emp"]
    emp.must_change_password = True
    db.commit()
    headers = auth(emp)
    res = client.get("/api/attendance/me/today", headers=headers)
    assert res.status_code == 403 and res.json()["detail"] == "PASSWORD_CHANGE_REQUIRED"
    res = client.post("/api/auth/change-password", headers=headers,
                      json={"current_password": "password123", "new_password": "a-new-password"})
    assert res.status_code == 200
    new_headers = {"Authorization": f"Bearer {res.json()['access_token']}"}
    assert client.get("/api/attendance/me/today", headers=new_headers).status_code == 200
    # Old token is revoked by the password change.
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_employee_cannot_create_employee(client, org):
    res = client.post("/api/employees", headers=auth(org["emp"]),
                      json={"email": "x@venxr-test.com", "full_name": "X Y"})
    assert res.status_code == 403


def test_manager_cannot_create_employee(client, org):
    res = client.post("/api/employees", headers=auth(org["lead"]),
                      json={"email": "x@venxr-test.com", "full_name": "X Y"})
    assert res.status_code == 403


def test_hr_creates_employee_with_temp_password(client, db, org):
    res = client.post("/api/employees", headers=auth(org["hr"]),
                      json={"email": "New.Person@venxr-test.com", "full_name": "New Person", "manager_id": org["lead"].id})
    assert res.status_code == 201
    body = res.json()
    assert body["email"] == "new.person@venxr-test.com" and len(body["temporary_password"]) >= 8
    login_res = login(client, "new.person@venxr-test.com", body["temporary_password"])
    assert login_res.status_code == 200 and login_res.json()["user"]["must_change_password"] is True


def test_hr_cannot_grant_admin_role(client, org):
    res = client.post("/api/employees", headers=auth(org["hr"]),
                      json={"email": "boss@venxr-test.com", "full_name": "Boss", "role": "SUPER_ADMIN"})
    assert res.status_code == 403
    res = client.put(f"/api/employees/{org['emp'].id}", headers=auth(org["hr"]), json={"role": "HR_ADMIN"})
    assert res.status_code == 403


def test_super_admin_can_grant_admin_role(client, org):
    res = client.put(f"/api/employees/{org['emp'].id}", headers=auth(org["superadmin"]), json={"role": "HR_ADMIN"})
    assert res.status_code == 200 and res.json()["role"] == "HR_ADMIN"


def test_employee_cannot_change_own_role_via_self_update(client, db, org):
    res = client.put("/api/employees/me", headers=auth(org["emp"]), json={"phone": "123", "role": "SUPER_ADMIN"})
    assert res.status_code == 200
    db.refresh(org["emp"])
    assert org["emp"].role == Role.EMPLOYEE and org["emp"].phone == "123"


def test_reporting_cycle_prevented(client, org):
    # Making the head report to their own (indirect) report would create a loop.
    res = client.post("/api/org/reporting-lines", headers=auth(org["hr"]),
                      json={"user_id": org["head"].id, "manager_id": org["emp"].id})
    assert res.status_code == 400 and "loop" in res.json()["detail"]


def test_assigning_report_promotes_employee_to_manager(client, db, org):
    res = client.post("/api/org/reporting-lines", headers=auth(org["hr"]),
                      json={"user_id": org["emp2"].id, "manager_id": org["emp"].id})
    assert res.status_code == 200
    db.refresh(org["emp"])
    assert org["emp"].role == Role.MANAGER


def test_profile_hides_private_details_from_colleagues(client, org):
    res = client.get(f"/api/employees/{org['emp'].id}", headers=auth(org["outsider"]))
    assert res.status_code == 200 and res.json()["details"] is None
    res = client.get(f"/api/employees/{org['emp'].id}", headers=auth(org["head"]))
    assert res.json()["details"]["email"] == org["emp"].email


def test_cannot_deactivate_manager_with_reports(client, org):
    res = client.put(f"/api/employees/{org['lead'].id}", headers=auth(org["hr"]), json={"is_active": False})
    assert res.status_code == 400


def test_csv_import_creates_people_and_reporting_lines(client, db, org):
    csv_text = (
        "email,full_name,designation,department,manager_email,role,joining_date\n"
        "c.report@venxr-test.com,C Report,Analyst,Analytics,c.boss@venxr-test.com,,2025-01-15\n"
        "c.boss@venxr-test.com,C Boss,Head of Analytics,Analytics,,,2023-06-01\n"
    )
    res = client.post("/api/employees/import", headers=auth(org["hr"]),
                      files={"file": ("people.csv", csv_text, "text/csv")})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["created"] == 2 and body["errors"] == 0
    report = db.query(User).filter_by(email="c.report@venxr-test.com").one()
    boss = db.query(User).filter_by(email="c.boss@venxr-test.com").one()
    assert report.manager_id == boss.id and boss.role == Role.MANAGER


def test_csv_import_is_all_or_nothing(client, db, org):
    csv_text = (
        "email,full_name,manager_email\n"
        "ok.person@venxr-test.com,OK Person,\n"
        "bad.person@venxr-test.com,Bad Person,missing.boss@venxr-test.com\n"
    )
    res = client.post("/api/employees/import", headers=auth(org["hr"]),
                      files={"file": ("people.csv", csv_text, "text/csv")})
    body = res.json()
    assert body["errors"] == 1 and body["created"] == 0
    assert db.query(User).filter_by(email="ok.person@venxr-test.com").first() is None

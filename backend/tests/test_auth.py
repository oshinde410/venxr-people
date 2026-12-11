"""Login, tokens, forced password change and server-side role enforcement (M0)."""
from app.enums import Role
from app.models import Organization, User
from app.security import hash_password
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


def test_company_registration_creates_first_super_admin(client):
    response = client.post("/api/auth/register-company", json={
        "company_name": "Acme Incorporated",
        "full_name": "Alex Founder",
        "email": "alex@acme.com",
        "password": "a-secure-company-password",
    })
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["user"]["role"] == "SUPER_ADMIN"
    assert body["user"]["is_active"] is True
    assert client.get(
        "/api/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"}
    ).json()["email"] == "alex@acme.com"


def test_public_registration_waits_for_company_approval(client, org):
    response = client.post("/api/auth/register", json={
        "email": "new.person@venxr-test.com",
        "full_name": "New Person",
        "password": "a-secure-password",
        "requested_role": "EMPLOYEE",
    })
    assert response.status_code == 202
    assert login(client, "new.person@venxr-test.com", "a-secure-password").status_code == 403
    pending = client.get("/api/auth/registrations/pending", headers=auth(org["hr"]))
    assert pending.status_code == 200
    registration = next(item for item in pending.json() if item["email"] == "new.person@venxr-test.com")
    approved = client.post(
        f"/api/auth/registrations/{registration['id']}/approve", headers=auth(org["hr"]),
    )
    assert approved.status_code == 200
    assert login(client, "new.person@venxr-test.com", "a-secure-password").status_code == 200


def test_venxr_new_accounts_allow_company_domains_but_demo_login_is_unchanged(client, db):
    venxr = Organization(
        name="Venxr", slug="venxr", email_domain="legacy.example", is_active=True,
    )
    db.add(venxr)
    db.commit()
    db.info["tenant_id"] = venxr.id
    demo_admin = User(
        tenant_id=venxr.id,
        email="admin@example.com",
        full_name="Demo Admin",
        role=Role.SUPER_ADMIN,
        password_hash=hash_password("password123"),
        must_change_password=False,
        is_active=True,
        approval_status="APPROVED",
    )
    db.add(demo_admin)
    db.commit()
    db.info["tenant_id"] = 1

    accepted = client.post("/api/auth/register", json={
        "email": "new.person@venxr.tech",
        "full_name": "New Person",
        "password": "a-secure-password",
        "requested_role": "EMPLOYEE",
    })
    assert accepted.status_code == 202
    accepted_alias = client.post("/api/auth/register", json={
        "email": "new.person@venanalytics.io",
        "full_name": "New Person",
        "password": "a-secure-password",
        "requested_role": "EMPLOYEE",
    })
    assert accepted_alias.status_code == 202
    db.info["tenant_id"] = venxr.id
    assert db.query(User).filter_by(email="new.person@venanalytics.io").one().tenant_id == venxr.id
    db.info["tenant_id"] = 1

    rejected = client.post("/api/auth/register", json={
        "email": "another.person@example.com",
        "full_name": "Another Person",
        "password": "a-secure-password",
        "requested_role": "EMPLOYEE",
    })
    assert rejected.status_code == 404

    demo_login = login(client, "admin@example.com")
    assert demo_login.status_code == 200
    assert demo_login.json()["user"]["email"] == "admin@example.com"
    assert login(client, "new.person@venxr.tech", "a-secure-password").status_code == 403
    assert login(client, "new.person@venanalytics.io", "a-secure-password").status_code == 403

    reserved_company_domain = client.post("/api/auth/register-company", json={
        "company_name": "Ven Analytics",
        "full_name": "New Founder",
        "email": "founder@venanalytics.io",
        "password": "a-secure-company-password",
    })
    assert reserved_company_domain.status_code == 409

    existing_demo_import = client.post(
        "/api/employees/import",
        headers=auth(demo_admin),
        files={"file": ("existing.csv", "email,full_name\nadmin@example.com,Demo Admin\n", "text/csv")},
    )
    assert existing_demo_import.status_code == 200
    assert existing_demo_import.json()["updated"] == 1
    wrong_domain_import = client.post(
        "/api/employees/import",
        headers=auth(demo_admin),
        files={"file": ("new.csv", "email,full_name\nnew@example.com,New Person\n", "text/csv")},
    )
    assert wrong_domain_import.status_code == 200
    assert wrong_domain_import.json()["errors"] == 1

    alias_import = client.post(
        "/api/employees/import",
        headers=auth(demo_admin),
        files={"file": ("alias.csv", "email,full_name\nnew.import@venanalytics.io,New Import\n", "text/csv")},
    )
    assert alias_import.status_code == 200
    assert alias_import.json()["created"] == 1
    assert alias_import.json()["errors"] == 0

    added_employee = client.post(
        "/api/employees",
        headers=auth(demo_admin),
        json={"email": "new.employee@venxr.tech", "full_name": "New Employee"},
    )
    assert added_employee.status_code == 201, added_employee.text
    added_alias_employee = client.post(
        "/api/employees",
        headers=auth(demo_admin),
        json={"email": "alias.employee@venanalytics.io", "full_name": "Alias Employee"},
    )
    assert added_alias_employee.status_code == 201, added_alias_employee.text

    wrong_domain_employee = client.post(
        "/api/employees",
        headers=auth(demo_admin),
        json={"email": "wrong.domain@example.com", "full_name": "Wrong Domain"},
    )
    assert wrong_domain_employee.status_code == 400
    change_domain = client.put(
        "/api/settings",
        headers=auth(demo_admin),
        json={
            "company_name": "Venxr",
            "email_domain": "legacy.example",
            "timezone": "Asia/Kolkata",
            "max_gps_accuracy_m": 150,
            "weekend_days": "6,7",
            "location_check_interval_hours": 2,
        },
    )
    assert change_domain.status_code == 400


def test_google_registration_with_venanalytics_domain_uses_venxr_org(client, db, monkeypatch):
    from types import SimpleNamespace
    from google.oauth2 import id_token
    from app.routers import auth as auth_router

    venxr = Organization(name="Venxr", slug="venxr", email_domain="venxr.tech", is_active=True)
    db.add(venxr)
    db.commit()
    monkeypatch.setattr(auth_router, "get_settings", lambda: SimpleNamespace(google_client_id="test-client"))
    monkeypatch.setattr(id_token, "verify_oauth2_token", lambda *_args: {
        "email": "google.user@venanalytics.io",
        "email_verified": True,
        "sub": "venanalytics-google-subject",
        "name": "Google User",
    })

    response = client.post("/api/auth/google", json={"credential": "fake-google-credential"})

    assert response.status_code == 200
    assert response.json()["pending_approval"] is True
    db.info["tenant_id"] = venxr.id
    user = db.query(User).filter_by(email="google.user@venanalytics.io").one()
    assert user.tenant_id == venxr.id


def test_tenant_user_and_employee_data_are_isolated(client, db, org):
    second_org = Organization(
        name="Other Company", slug="other-company", email_domain="other-company.com", is_active=True,
    )
    db.add(second_org)
    db.commit()
    db.info["tenant_id"] = second_org.id
    other_user = User(
        tenant_id=second_org.id,
        email="employee@other-company.com",
        full_name="Other Employee",
        role=Role.EMPLOYEE,
        password_hash=hash_password("other-password"),
        must_change_password=False,
        is_active=True,
    )
    db.add(other_user)
    db.commit()
    db.info["tenant_id"] = 1

    own_people = client.get("/api/employees", headers=auth(org["superadmin"]))
    assert own_people.status_code == 200
    assert all(person["email"] != other_user.email for person in own_people.json())
    other_login = login(client, other_user.email, "other-password")
    assert other_login.status_code == 200, other_login.text
    other_headers = {"Authorization": f"Bearer {other_login.json()['access_token']}"}
    other_people = client.get("/api/employees", headers=other_headers)
    assert other_people.status_code == 200
    assert [person["email"] for person in other_people.json()] == [other_user.email]


def test_google_registration_is_pending_and_scoped_to_email_domain(client, db, monkeypatch):
    from types import SimpleNamespace
    from google.oauth2 import id_token
    from app.routers import auth as auth_router

    monkeypatch.setattr(auth_router, "get_settings", lambda: SimpleNamespace(google_client_id="test-client"))
    monkeypatch.setattr(id_token, "verify_oauth2_token", lambda *_args: {
        "email": "google.user@venxr-test.com",
        "email_verified": True,
        "sub": "google-subject",
        "name": "Google User",
    })
    response = client.post("/api/auth/google", json={"credential": "fake-google-credential"})
    assert response.status_code == 200
    assert response.json()["pending_approval"] is True
    google_user = db.query(User).filter_by(email="google.user@venxr-test.com").one()
    assert google_user.approval_status == "PENDING"
    assert google_user.google_sub == "google-subject"


def test_registration_with_profile_details_is_visible_to_hr(client, org):
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    response = client.post(
        "/api/auth/register-with-profile",
        data={
            "email": "profile.person@venxr-test.com",
            "full_name": "Profile Person",
            "password": "a-secure-password",
            "requested_role": "EMPLOYEE",
            "birth_date": "1995-04-12",
            "phone": "+91 98765 43210",
        },
        files={"profile_image": ("me.png", png, "image/png")},
    )
    assert response.status_code == 202, response.text

    pending = client.get("/api/auth/registrations/pending", headers=auth(org["hr"]))
    registration = next(item for item in pending.json() if item["email"] == "profile.person@venxr-test.com")
    assert registration["birth_date"] == "1995-04-12"
    assert registration["phone"] == "+91 98765 43210"
    assert registration["has_photo"] is True

    photo = client.get(f"/api/employees/{registration['id']}/photo", headers=auth(org["hr"]))
    assert photo.status_code == 200 and photo.content == png


def test_registration_with_profile_rejects_invalid_details(client, org):
    response = client.post("/api/auth/register-with-profile", data={
        "email": "future.person@venxr-test.com",
        "full_name": "Future Person",
        "password": "a-secure-password",
        "birth_date": "2999-01-01",
    })
    assert response.status_code == 422

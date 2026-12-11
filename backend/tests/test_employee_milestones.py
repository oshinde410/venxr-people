from datetime import date
from types import SimpleNamespace

from sqlalchemy.orm import sessionmaker

from app.models import MilestoneEmail, User
from app.services import milestones
from app.services import email as email_service
from app.services.email import EmailDeliveryError
from tests.conftest import auth


def test_employee_create_sends_temporary_password_and_birth_date(client, db, org, monkeypatch):
    sent = []
    monkeypatch.setattr("app.services.email.send_email", lambda *args, **kwargs: sent.append((args, kwargs)))
    response = client.post(
        "/api/employees",
        headers=auth(org["hr"]),
        json={
            "email": "new.person@venxr-test.com",
            "full_name": "New Person",
            "role": "EMPLOYEE",
            "birth_date": "1992-05-10",
            "joining_date": "2025-12-10",
        },
    )

    assert response.status_code == 201, response.text
    result = response.json()
    assert result["email_sent"] is True and result["temporary_password"]
    assert len(sent) == 1
    assert sent[0][0][0] == "new.person@venxr-test.com"
    assert result["temporary_password"] in sent[0][0][2]
    assert sent[0][1]["reply_to"] == org["hr"].email
    created = db.query(User).filter_by(email="new.person@venxr-test.com").one()
    assert created.birth_date == date(1992, 5, 10)
    assert created.must_change_password is True


def test_smtp_uses_shared_sender_and_company_reply_to(monkeypatch):
    sent = []

    class FakeSMTP:
        def __init__(self, *_args, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def ehlo(self):
            pass

        def starttls(self):
            pass

        def login(self, *_args):
            pass

        def send_message(self, message):
            sent.append(message)
            return {}

    monkeypatch.setattr(email_service, "get_settings", lambda: SimpleNamespace(
        smtp_host="smtp.example.test",
        smtp_port=587,
        smtp_username="account",
        smtp_password="secret",
        smtp_from_email="verified@example.test",
        smtp_from_name="Venxr People",
        smtp_starttls=True,
        smtp_ssl=False,
    ))
    monkeypatch.setattr(email_service.smtplib, "SMTP", FakeSMTP)
    email_service.send_email(
        "employee@example.test", "Welcome", "Temporary password",
        reply_to="hr@example.test", from_name="Example HR",
    )
    assert sent[0]["From"] == "Example HR <verified@example.test>"
    assert sent[0]["To"] == "employee@example.test"
    assert sent[0]["Reply-To"] == "hr@example.test"


def test_employee_create_surfaces_email_delivery_failure(client, org, monkeypatch):
    def fail(*_args, **_kwargs):
        raise EmailDeliveryError("Email delivery is not configured.")

    monkeypatch.setattr("app.services.email.send_email", fail)
    response = client.post(
        "/api/employees",
        headers=auth(org["hr"]),
        json={"email": "new.person@venxr-test.com", "full_name": "New Person"},
    )
    assert response.status_code == 201
    assert response.json()["email_sent"] is False
    assert "not configured" in response.json()["email_error"]
    assert response.json()["temporary_password"]


def test_birth_date_is_visible_to_employee_and_hr_but_not_managers(client, db, org):
    org["emp"].birth_date = date(1990, 5, 10)
    db.commit()
    own = client.get(f"/api/employees/{org['emp'].id}", headers=auth(org["emp"]))
    manager = client.get(f"/api/employees/{org['emp'].id}", headers=auth(org["head"]))
    hr = client.get(f"/api/employees/{org['emp'].id}", headers=auth(org["hr"]))
    assert own.json()["details"]["birth_date"] == "1990-05-10"
    assert manager.json()["details"]["birth_date"] is None
    assert manager.json()["details"]["location_monitoring_consent_at"] is None
    assert hr.json()["details"]["birth_date"] == "1990-05-10"


def test_milestone_emails_are_tenant_local_deduplicated_and_retried_safely(
    db, org, frozen, monkeypatch,
):
    employee = org["emp"]
    employee.birth_date = date(1990, 12, 10)
    employee.joining_date = date(2023, 12, 10)
    org["hr"].birth_date = date(1991, 12, 10)
    db.commit()
    test_session_factory = sessionmaker(bind=db.get_bind(), autoflush=False, expire_on_commit=False)

    def tenant_session():
        session = test_session_factory()
        session.info["tenant_id"] = 1
        return session

    sent = []
    monkeypatch.setattr(milestones, "SessionLocal", tenant_session)
    monkeypatch.setattr(
        milestones, "send_email",
        lambda *args, **kwargs: sent.append((args, kwargs)),
    )
    milestones.process_milestone_emails()

    entries = db.query(MilestoneEmail).order_by(MilestoneEmail.event_type).all()
    assert len(entries) == 3
    assert all(entry.status == "SENT" and entry.attempts == 1 for entry in entries)
    assert len(sent) == 3
    sent_reply_to = {call[0][0]: call[1]["reply_to"] for call in sent}
    assert sent_reply_to[employee.email] == org["hr"].email
    assert sent_reply_to[org["hr"].email] == org["superadmin"].email
    assert any("birthday" in call[0][1].lower() for call in sent)
    assert any("2 years" in call[0][1] for call in sent)

    milestones.process_milestone_emails()
    assert len(sent) == 3
    assert db.query(MilestoneEmail).count() == 3


def test_hr_can_change_location_interval_but_employee_cannot(client, org):
    updated = client.put(
        "/api/settings/location-monitoring",
        headers=auth(org["hr"]),
        json={"location_check_interval_hours": 3},
    )
    assert updated.status_code == 200 and updated.json()["location_check_interval_hours"] == 3
    denied = client.put(
        "/api/settings/location-monitoring",
        headers=auth(org["emp"]),
        json={"location_check_interval_hours": 4},
    )
    assert denied.status_code == 403
    invalid = client.put(
        "/api/settings/location-monitoring",
        headers=auth(org["hr"]),
        json={"location_check_interval_hours": 24},
    )
    assert invalid.status_code == 422

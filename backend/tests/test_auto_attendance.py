from datetime import datetime

from app.enums import ClosedBy
from app.models import AttendanceSession
from tests.conftest import auth, north_of_office


def pos(metres: float, accuracy: float = 12):
    latitude, longitude = north_of_office(metres)
    return {"latitude": latitude, "longitude": longitude, "accuracy_m": accuracy}


def sample(client, user, position=None, location_status="CAPTURED"):
    return client.post(
        "/api/attendance/auto-attendance/sample",
        headers=auth(user),
        json={"position": position, "location_status": location_status},
    )


def enable_auto_attendance(client, user):
    return client.post("/api/auth/auto-attendance-consent", headers=auth(user))


def test_auto_attendance_requires_consent_and_checks_in_then_checks_out_after_grace(
    client, db, office, org, frozen,
):
    assert sample(client, org["emp"], pos(20)).status_code == 403
    consent = enable_auto_attendance(client, org["emp"])
    assert consent.status_code == 200
    assert consent.json()["location_consent_at"]
    assert consent.json()["auto_attendance_consent_at"]

    entered = sample(client, org["emp"], pos(20))
    assert entered.status_code == 200, entered.text
    assert entered.json()["action"] == "CHECKED_IN"
    session = db.query(AttendanceSession).one()
    assert session.status == "ACTIVE"

    first_outside = sample(client, org["emp"], pos(800))
    assert first_outside.json()["action"] == "NONE"
    assert first_outside.json()["state"] == "OUTSIDE"
    assert first_outside.json()["outside_since"]
    assert first_outside.json()["checkout_in_seconds"] == 120

    frozen.advance(minutes=1)
    halfway = sample(client, org["emp"], pos(800))
    assert halfway.json()["action"] == "NONE"
    assert halfway.json()["checkout_in_seconds"] == 60
    frozen.advance(minutes=1)
    checked_out = sample(client, org["emp"], pos(800))
    assert checked_out.status_code == 200, checked_out.text
    assert checked_out.json()["action"] == "CHECKED_OUT"
    assert checked_out.json()["checkout_in_seconds"] is None
    db.refresh(session)
    assert session.status == "COMPLETED"
    assert session.closed_by == ClosedBy.AUTO_GEOFENCE


def test_unknown_location_resets_continuous_outside_grace(client, db, office, org, frozen):
    enable_auto_attendance(client, org["emp"])
    assert sample(client, org["emp"], pos(20)).json()["action"] == "CHECKED_IN"
    assert sample(client, org["emp"], pos(800)).json()["outside_since"]

    frozen.advance(minutes=1)
    unknown = sample(client, org["emp"], location_status="DENIED")
    assert unknown.json()["state"] == "UNKNOWN"
    assert unknown.json()["outside_since"] is None

    frozen.advance(minutes=3)
    restarted = sample(client, org["emp"], pos(800))
    assert restarted.json()["action"] == "NONE"
    assert datetime.fromisoformat(restarted.json()["outside_since"].replace("Z", "+00:00")) == frozen.now
    assert restarted.json()["checkout_in_seconds"] == 120


def test_manual_checkout_suppresses_auto_reentry_until_device_is_outside(
    client, db, office, org, frozen,
):
    enable_auto_attendance(client, org["emp"])
    assert sample(client, org["emp"], pos(20)).json()["action"] == "CHECKED_IN"
    manual = client.post(
        "/api/attendance/check-out",
        headers=auth(org["emp"]),
        json={"position": pos(20), "location_status": "CAPTURED"},
    )
    assert manual.status_code == 200
    assert sample(client, org["emp"], pos(20)).json()["action"] == "NONE"

    assert sample(client, org["emp"], pos(800)).json()["action"] == "NONE"
    assert sample(client, org["emp"], pos(20)).json()["action"] == "CHECKED_IN"


def test_auto_attendance_does_not_change_an_active_wfh_session(client, db, org, frozen):
    from datetime import date
    from app.enums import RequestStatus
    from app.models import WfhDate, WfhRequest

    request = WfhRequest(user_id=org["emp"].id, reason="test", status=RequestStatus.APPROVED)
    request.dates.append(WfhDate(user_id=org["emp"].id, date=date(2025, 12, 10)))
    db.add(request)
    db.commit()
    enable_auto_attendance(client, org["emp"])
    checked_in = client.post(
        "/api/attendance/check-in",
        headers=auth(org["emp"]),
        json={"position": pos(30_000), "location_consent": True},
    )
    assert checked_in.status_code == 200

    result = sample(client, org["emp"], pos(800))
    assert result.status_code == 200
    assert result.json()["state"] == "WFH"
    assert result.json()["action"] == "NONE"

"""GPS attendance end to end through the API (M1)."""
from datetime import date, datetime, timedelta, timezone

from app.enums import RequestStatus, Role, SessionStatus
from app.models import (
    AttendanceSession, AuditLog, LeaveRequest, LocationCheck, Notification, Office, Organization, User, WfhDate,
    WfhRequest,
)
from tests.conftest import auth, north_of_office


def pos(metres: float, accuracy: float = 12):
    lat, lng = north_of_office(metres)
    return {"latitude": lat, "longitude": lng, "accuracy_m": accuracy}


def check_in(client, user, position=None, consent=True):
    return client.post("/api/attendance/check-in", headers=auth(user),
                       json={"position": position, "location_consent": consent})


def check_out(client, user, position=None, location_status="UNAVAILABLE"):
    return client.post("/api/attendance/check-out", headers=auth(user),
                       json={"position": position, "location_status": location_status})


def approve_wfh(db, user, day: date):
    req = WfhRequest(user_id=user.id, reason="test", status=RequestStatus.APPROVED)
    req.dates.append(WfhDate(user_id=user.id, date=day))
    db.add(req)
    db.commit()


def test_check_in_inside_geofence(client, db, office, org, frozen):
    initial = client.get("/api/attendance/me/today", headers=auth(org["emp"])).json()
    assert initial["location_points"] == []
    res = check_in(client, org["emp"], pos(40))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "CHECKED_IN"
    assert body["active_session"]["mode"] == "OFFICE"
    assert body["active_session"]["office_name"] == "Pune HQ"
    session = db.query(AttendanceSession).one()
    assert session.check_in_lat is not None and 39 < session.check_in_distance_m < 41
    assert body["location_points"] == [{
        "session_id": session.id, "action": "CHECK_IN",
        "latitude": session.check_in_lat, "longitude": session.check_in_lng,
    }]
    assert "check_in_lat" not in res.text
    manager_history = client.get(f"/api/attendance/users/{org['emp'].id}/history", headers=auth(org["lead"]))
    assert manager_history.status_code == 200
    assert "latitude" not in manager_history.text and "location_points" not in manager_history.text


def test_periodic_location_checks_require_separate_consent_and_report_three_outside_samples(
    client, db, office, org, frozen,
):
    assert check_in(client, org["emp"], pos(10)).status_code == 200
    status_res = client.get("/api/attendance/location-monitor/status", headers=auth(org["emp"]))
    assert status_res.status_code == 200
    assert status_res.json()["active"] is False
    assert status_res.json()["consent_required"] is True

    consent = client.post("/api/auth/location-monitoring-consent", headers=auth(org["emp"]))
    assert consent.status_code == 200
    monitor = client.get("/api/attendance/location-monitor/status", headers=auth(org["emp"])).json()
    assert monitor["active"] is True and monitor["interval_hours"] == 2
    assert client.post("/api/attendance/location-monitor/check", headers=auth(org["emp"]),
                       json={"position": pos(10)}).status_code == 429

    for consecutive in (1, 2, 3):
        frozen.advance(hours=2)
        result = client.post(
            "/api/attendance/location-monitor/check",
            headers=auth(org["emp"]),
            json={"position": pos(800)},
        )
        assert result.status_code == 200, result.text
        assert result.json()["result"] == "OUTSIDE"
        assert result.json()["consecutive_outside"] == consecutive
        assert result.json()["hr_notified"] is (consecutive == 3)

    assert db.query(LocationCheck).count() == 3
    assert db.query(Notification).filter(Notification.user_id == org["hr"].id).count() == 1


def test_unknown_periodic_location_sample_resets_outside_streak(client, db, office, org, frozen):
    check_in(client, org["emp"], pos(10))
    client.post("/api/auth/location-monitoring-consent", headers=auth(org["emp"]))

    def sample(body):
        frozen.advance(hours=2)
        return client.post("/api/attendance/location-monitor/check", headers=auth(org["emp"]), json=body)

    first = sample({"position": pos(800)})
    assert first.json()["consecutive_outside"] == 1
    unknown = sample({"location_status": "DENIED"})
    assert unknown.json()["result"] == "UNKNOWN" and unknown.json()["consecutive_outside"] == 0
    after_unknown = sample({"position": pos(800)})
    assert after_unknown.json()["consecutive_outside"] == 1
    assert db.query(Notification).filter(Notification.user_id == org["hr"].id).count() == 0


def test_periodic_location_monitor_stops_after_checkout(client, office, org, frozen):
    check_in(client, org["emp"], pos(10))
    client.post("/api/auth/location-monitoring-consent", headers=auth(org["emp"]))
    frozen.advance(hours=2)
    assert check_out(client, org["emp"]).status_code == 200
    status_res = client.get("/api/attendance/location-monitor/status", headers=auth(org["emp"]))
    assert status_res.status_code == 200 and status_res.json()["active"] is False
    stopped = client.post("/api/attendance/location-monitor/check", headers=auth(org["emp"]),
                          json={"position": pos(10)})
    assert stopped.status_code == 409


def test_periodic_location_monitor_never_tracks_wfh_sessions(client, db, office, org, frozen):
    approve_wfh(db, org["emp"], date(2025, 12, 10))
    assert check_in(client, org["emp"], pos(30_000)).status_code == 200
    assert client.post("/api/auth/location-monitoring-consent", headers=auth(org["emp"])).status_code == 200
    status_res = client.get("/api/attendance/location-monitor/status", headers=auth(org["emp"]))
    assert status_res.status_code == 200 and status_res.json()["active"] is False
    blocked = client.post(
        "/api/attendance/location-monitor/check",
        headers=auth(org["emp"]),
        json={"position": pos(30_000)},
    )
    assert blocked.status_code == 409


def test_periodic_location_monitor_uses_polygon_boundary(client, db, office, org, frozen):
    office.geofence_type = "POLYGON"
    office.boundary = [
        [office.latitude + 0.0015, office.longitude - 0.0015],
        [office.latitude + 0.0015, office.longitude + 0.0015],
        [office.latitude - 0.0015, office.longitude + 0.0015],
        [office.latitude - 0.0015, office.longitude - 0.0015],
    ]
    office.boundary_buffer_m = 0
    db.commit()
    assert check_in(client, org["emp"], pos(140)).status_code == 200
    client.post("/api/auth/location-monitoring-consent", headers=auth(org["emp"]))

    frozen.advance(hours=2)
    inside = client.post(
        "/api/attendance/location-monitor/check",
        headers=auth(org["emp"]),
        json={"position": pos(140)},
    )
    assert inside.status_code == 200 and inside.json()["result"] == "INSIDE"


def test_check_in_outside_geofence_rejected(client, db, office, org, frozen):
    res = check_in(client, org["emp"], pos(800))
    assert res.status_code == 403
    assert res.json()["detail"]["code"] == "OUTSIDE_GEOFENCE"
    assert db.query(AttendanceSession).count() == 0


def test_check_in_at_boundary(client, db, office, org, frozen):
    assert check_in(client, org["emp"], pos(99.5)).status_code == 200
    assert check_in(client, org["emp2"], pos(100.6)).status_code == 403


def test_check_in_requires_consent(client, office, org, frozen):
    res = check_in(client, org["emp"], pos(10), consent=False)
    assert res.status_code == 400 and res.json()["detail"]["code"] == "CONSENT_REQUIRED"


def test_check_in_without_location_rejected_on_office_day(client, office, org, frozen):
    res = check_in(client, org["emp"], None)
    assert res.status_code == 400 and res.json()["detail"]["code"] == "LOCATION_REQUIRED"


def test_check_in_low_accuracy_rejected(client, office, org, frozen):
    res = check_in(client, org["emp"], pos(10, accuracy=900))
    assert res.status_code == 403 and res.json()["detail"]["code"] == "LOW_ACCURACY"


def test_invalid_coordinates_rejected_by_validation(client, office, org, frozen):
    res = check_in(client, org["emp"], {"latitude": 123, "longitude": 10, "accuracy_m": 5})
    assert res.status_code == 422


def test_inactive_office_is_ignored(client, db, office, org, frozen):
    office.is_active = False
    db.commit()
    res = check_in(client, org["emp"], pos(10))
    assert res.json()["detail"]["code"] == "NO_OFFICE_CONFIGURED"


def test_duplicate_check_in_rejected(client, db, office, org, frozen):
    assert check_in(client, org["emp"], pos(10)).status_code == 200
    res = check_in(client, org["emp"], pos(10))
    assert res.status_code == 409 and res.json()["detail"]["code"] == "ALREADY_CHECKED_IN"
    assert db.query(AttendanceSession).count() == 1


def test_check_out_without_check_in(client, office, org, frozen):
    res = check_out(client, org["emp"])
    assert res.status_code == 409 and res.json()["detail"]["code"] == "NOT_CHECKED_IN"


def test_hr_manual_attendance_is_audited_and_appears_in_employee_history(client, db, org, frozen):
    response = client.post(
        "/api/attendance/admin/manual-entries",
        headers=auth(org["hr"]),
        json={
            "employee_id": org["emp"].id,
            "work_date": "2025-12-09",
            "check_in_time": "09:00",
            "check_out_time": "17:30",
            "mode": "OFFICE",
            "reason": "Employee forgot to check in",
        },
    )
    assert response.status_code == 201, response.text
    entry = response.json()
    assert entry["status"] == "COMPLETED" and entry["closed_by"] == "ADMIN"
    assert entry["minutes"] == 510

    history = client.get(
        "/api/attendance/me/history",
        headers=auth(org["emp"]),
        params={"start": "2025-12-09", "end": "2025-12-09"},
    )
    assert history.status_code == 200
    assert history.json()[0]["sessions"][0]["id"] == entry["id"]
    assert history.json()[0]["sessions"][0]["closed_by"] == "ADMIN"

    audit = db.query(AuditLog).filter_by(action="attendance.manual_entry_created").one()
    assert audit.actor_id == org["hr"].id
    assert audit.details["reason"] == "Employee forgot to check in"
    notice = db.query(Notification).filter_by(user_id=org["emp"].id).one()
    assert "added attendance" in notice.body


def test_manual_attendance_rejects_employee_actor_overlap_and_future_checkout(client, db, org, frozen):
    path = "/api/attendance/admin/manual-entries"
    body = {
        "employee_id": org["emp"].id,
        "work_date": "2025-12-09",
        "check_in_time": "09:00",
        "check_out_time": "17:30",
        "reason": "Forgotten punch",
    }
    assert client.post(path, headers=auth(org["emp"]), json=body).status_code == 403
    assert client.post(path, headers=auth(org["hr"]), json=body).status_code == 201
    assert client.post(path, headers=auth(org["hr"]), json=body).status_code == 409

    future = {**body, "work_date": "2025-12-10", "check_out_time": "18:00"}
    response = client.post(path, headers=auth(org["hr"]), json=future)
    assert response.status_code == 400
    assert "future" in response.json()["detail"]


def test_hr_cannot_add_manual_attendance_for_another_tenant(client, db, org):
    other_org = Organization(
        name="Other Company", slug="manual-other-company", email_domain="manual-other.test", is_active=True,
    )
    db.add(other_org)
    db.commit()
    db.info["tenant_id"] = other_org.id
    other_employee = User(
        tenant_id=other_org.id,
        email="person@manual-other.test",
        full_name="Other Person",
        role=Role.EMPLOYEE,
        password_hash="unused-test-password",
        must_change_password=False,
    )
    db.add(other_employee)
    db.commit()
    db.info["tenant_id"] = 1

    response = client.post(
        "/api/attendance/admin/manual-entries",
        headers=auth(org["hr"]),
        json={
            "employee_id": other_employee.id,
            "work_date": "2025-12-09",
            "check_in_time": "09:00",
            "check_out_time": "17:00",
            "reason": "Employee forgot to check in",
        },
    )
    assert response.status_code == 404

def test_check_out_from_anywhere_and_minutes_are_exact(client, db, office, org, frozen):
    assert check_in(client, org["emp"], pos(10)).status_code == 200
    frozen.advance(hours=8, minutes=35, seconds=59)
    # Live counter before check-out
    today = client.get("/api/attendance/me/today", headers=auth(org["emp"])).json()
    assert today["total_minutes"] == 515 and today["completed_minutes"] == 0
    # Check out 50 km away — allowed.
    res = check_out(client, org["emp"], pos(50_000))
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "CHECKED_OUT" and body["total_minutes"] == 515
    assert body["sessions"][0]["checkout_location"] == "CAPTURED"
    assert [point["action"] for point in body["location_points"]] == ["CHECK_IN", "CHECK_OUT"]


def test_check_out_without_location_still_records_time(client, db, office, org, frozen):
    check_in(client, org["emp"], pos(10))
    frozen.advance(hours=1)
    res = check_out(client, org["emp"], None, "DENIED")
    assert res.status_code == 200
    session = db.query(AttendanceSession).one()
    db.refresh(session)
    assert session.check_out_location_status == "DENIED" and session.check_out_lat is None


def test_multiple_sessions_in_a_day_add_up(client, office, org, frozen):
    check_in(client, org["emp"], pos(10))
    frozen.advance(hours=2)
    check_out(client, org["emp"], pos(10))
    frozen.advance(hours=1)  # lunch
    check_in(client, org["emp"], pos(10))
    frozen.advance(hours=3)
    body = client.get("/api/attendance/me/today", headers=auth(org["emp"])).json()
    assert body["completed_minutes"] == 120 and body["total_minutes"] == 300 and len(body["sessions"]) == 2


def test_forgotten_check_out_becomes_missed_punch_not_fake_time(client, db, office, org, frozen):
    check_in(client, org["emp"], pos(10))
    frozen.advance(days=1)  # next day
    res = check_out(client, org["emp"])
    assert res.status_code == 409 and res.json()["detail"]["code"] == "MISSED_CHECKOUT"
    session = db.query(AttendanceSession).one()
    db.refresh(session)
    assert session.status == SessionStatus.MISSED_CHECKOUT and session.check_out_at is None
    # The person can check in fresh today.
    assert check_in(client, org["emp"], pos(10)).status_code == 200
    today = client.get("/api/attendance/me/today", headers=auth(org["emp"])).json()
    assert len(today["missed_checkouts"]) == 1


def test_regularisation_of_missed_checkout(client, db, office, org, frozen):
    check_in(client, org["emp"], pos(10))
    first_in = frozen.now
    frozen.advance(days=1)
    client.get("/api/attendance/me/today", headers=auth(org["emp"]))  # triggers stale closure
    session = db.query(AttendanceSession).one()
    out = (first_in + timedelta(hours=9)).isoformat()
    res = client.post("/api/attendance/regularisations", headers=auth(org["emp"]),
                      json={"session_id": session.id, "requested_check_out": out, "reason": "Forgot to check out"})
    assert res.status_code == 201, res.text
    reg_id = res.json()["id"]
    # Outsider manager cannot approve; own manager can.
    assert client.post(f"/api/attendance/regularisations/{reg_id}/approve", headers=auth(org["other_mgr"]),
                       json={}).status_code == 403
    assert client.post(f"/api/attendance/regularisations/{reg_id}/approve", headers=auth(org["lead"]),
                       json={}).status_code == 200
    db.expire_all()
    session = db.query(AttendanceSession).one()
    assert session.status == SessionStatus.COMPLETED and session.closed_by == "REGULARISATION"
    history = client.get("/api/attendance/me/history", headers=auth(org["emp"]),
                         params={"start": "2025-12-01", "end": "2025-12-11"}).json()
    assert history[-1]["minutes"] == 540


def test_approved_wfh_allows_remote_check_in(client, db, office, org, frozen):
    approve_wfh(db, org["emp"], date(2025, 12, 10))
    res = check_in(client, org["emp"], pos(30_000))
    assert res.status_code == 200 and res.json()["active_session"]["mode"] == "WFH"
    assert res.json()["location_points"] == []
    session = db.query(AttendanceSession).one()
    assert session.check_in_lat is None  # home location is not stored


def test_approved_wfh_allows_check_in_without_gps(client, db, office, org, frozen):
    approve_wfh(db, org["emp"], date(2025, 12, 10))
    assert check_in(client, org["emp"], None).status_code == 200


def test_wfh_on_another_day_does_not_unlock(client, db, office, org, frozen):
    approve_wfh(db, org["emp"], date(2025, 12, 11))
    assert check_in(client, org["emp"], pos(30_000)).status_code == 403


def test_pending_wfh_does_not_unlock(client, db, office, org, frozen):
    req = WfhRequest(user_id=org["emp"].id, reason="test", status=RequestStatus.PENDING)
    req.dates.append(WfhDate(user_id=org["emp"].id, date=date(2025, 12, 10)))
    db.add(req)
    db.commit()
    assert check_in(client, org["emp"], pos(30_000)).status_code == 403


def test_wfh_person_inside_office_is_marked_office(client, db, office, org, frozen):
    approve_wfh(db, org["emp"], date(2025, 12, 10))
    res = check_in(client, org["emp"], pos(10))
    assert res.json()["active_session"]["mode"] == "OFFICE"


def test_full_day_leave_blocks_check_in_but_half_day_does_not(client, db, office, org, frozen, leave_types):
    db.add(LeaveRequest(user_id=org["emp"].id, leave_type_id=leave_types["CL"].id, start_date=date(2025, 12, 10),
                        end_date=date(2025, 12, 10), days=1, reason="x", status=RequestStatus.APPROVED))
    db.add(LeaveRequest(user_id=org["emp2"].id, leave_type_id=leave_types["CL"].id, start_date=date(2025, 12, 10),
                        end_date=date(2025, 12, 10), days=0.5, half_day=True, half_day_session="FIRST_HALF",
                        reason="x", status=RequestStatus.APPROVED))
    db.commit()
    res = check_in(client, org["emp"], pos(10))
    assert res.status_code == 409 and res.json()["detail"]["code"] == "ON_LEAVE"
    assert check_in(client, org["emp2"], pos(10)).status_code == 200


def test_office_location_change_applies_to_new_check_ins(client, db, office, org, frozen):
    res = client.put(f"/api/offices/{office.id}", headers=auth(org["superadmin"]), json={
        "name": "Pune HQ", "latitude": 19.0, "longitude": 73.0, "radius_m": 100, "is_active": True})
    assert res.status_code == 200
    assert check_in(client, org["emp"], pos(10)).status_code == 403


def test_only_super_admin_configures_offices(client, office, org):
    body = {"name": "New", "latitude": 18.5, "longitude": 73.8, "radius_m": 150, "is_active": True}
    assert client.post("/api/offices", headers=auth(org["hr"]), json=body).status_code == 403
    assert client.post("/api/offices", headers=auth(org["emp"]), json=body).status_code == 403
    created = client.post("/api/offices", headers=auth(org["superadmin"]), json=body)
    assert created.status_code == 201
    inactive = client.post("/api/offices", headers=auth(org["superadmin"]), json={
        **body, "name": "Inactive", "is_active": False,
    })
    assert inactive.status_code == 201
    # The names endpoint stays names-only; geofence coordinates have a separate authenticated endpoint.
    names = client.get("/api/offices/names", headers=auth(org["emp"])).json()
    assert {"latitude", "longitude"}.isdisjoint(names[0])
    assert client.get("/api/offices", headers=auth(org["emp"])).status_code == 403
    assert client.get("/api/offices/geofences").status_code == 401
    geofences = client.get("/api/offices/geofences", headers=auth(org["emp"])).json()
    assert any(
        fence["id"] == office.id
        and fence["name"] == office.name
        and fence["latitude"] == office.latitude
        and fence["longitude"] == office.longitude
        and fence["radius_m"] == office.radius_m
        for fence in geofences
    )
    assert any(
        fence["id"] == created.json()["id"]
        and fence["name"] == "New"
        and fence["latitude"] == 18.5
        and fence["longitude"] == 73.8
        and fence["radius_m"] == 150
        for fence in geofences
    )
    assert all(item["id"] != inactive.json()["id"] for item in geofences)


def test_employee_cannot_view_team_attendance(client, org, frozen):
    assert client.get("/api/attendance/team", headers=auth(org["emp"])).status_code == 403
    assert client.get("/api/attendance/export", headers=auth(org["emp"])).status_code == 403


def test_manager_sees_only_own_team(client, db, office, org, frozen):
    check_in(client, org["emp"], pos(10))
    check_in(client, org["outsider"], pos(10))
    body = client.get("/api/attendance/team", headers=auth(org["head"])).json()
    names = {r["user"]["full_name"] for r in body["rows"]}
    assert names == {"Lee Lead", "Eve Employee", "Eli Employee"}  # direct + indirect reports
    statuses = {r["user"]["full_name"]: r["status"] for r in body["rows"]}
    assert statuses["Eve Employee"] == "IN_OFFICE" and statuses["Eli Employee"] == "NOT_CHECKED_IN"
    assert "latitude" not in str(body)


def test_manager_cannot_open_another_teams_history(client, org, frozen):
    res = client.get(f"/api/attendance/users/{org['outsider'].id}/history", headers=auth(org["lead"]))
    assert res.status_code == 404
    res = client.get(f"/api/attendance/users/{org['emp'].id}/history", headers=auth(org["head"]))
    assert res.status_code == 200


def test_admin_sees_everyone_and_exports_csv(client, db, office, org, frozen):
    check_in(client, org["emp"], pos(10))
    frozen.advance(minutes=90)
    check_out(client, org["emp"], pos(10))
    body = client.get("/api/attendance/team", headers=auth(org["hr"])).json()
    assert len(body["rows"]) == 8
    res = client.get("/api/attendance/export", headers=auth(org["hr"]),
                     params={"start": "2025-12-10", "end": "2025-12-10"})
    assert res.status_code == 200 and res.headers["content-type"].startswith("text/csv")
    lines = res.text.strip().splitlines()
    assert lines[0].startswith("date,employee") and "Eve Employee" in lines[1] and ",90,01:30," in lines[1]


def test_manager_export_excludes_other_teams(client, db, office, org, frozen):
    check_in(client, org["outsider"], pos(10))
    res = client.get("/api/attendance/export", headers=auth(org["lead"]),
                     params={"start": "2025-12-10", "end": "2025-12-10"})
    assert "Out Sider" not in res.text


def test_work_date_uses_company_timezone(client, db, office, org, frozen):
    # 23:00 IST on 10 Dec is 17:30 UTC — still 10 Dec locally.
    frozen.set(datetime(2025, 12, 10, 17, 30, tzinfo=timezone.utc))
    check_in(client, org["emp"], pos(10))
    assert db.query(AttendanceSession).one().work_date == date(2025, 12, 10)
    # 00:30 IST on 11 Dec is 19:00 UTC on 10 Dec.
    frozen.set(datetime(2025, 12, 10, 19, 0, tzinfo=timezone.utc))
    body = client.get("/api/attendance/me/today", headers=auth(org["emp"])).json()
    assert body["date"] == "2025-12-11" and body["status"] == "NOT_CHECKED_IN"

"""Leave (M2) and WFH (M3) workflows, balances, routing and their link to attendance."""
from decimal import Decimal

from app.models import Holiday, LeaveBalance, Notification
from tests.conftest import auth, north_of_office

# Frozen "today" is Wed 10 Dec 2025.


def apply(client, user, type_id, start, end=None, half_day=False, session=None, reason="Family function"):
    return client.post("/api/leave/requests", headers=auth(user), json={
        "leave_type_id": type_id, "start_date": start, "end_date": end or start,
        "half_day": half_day, "half_day_session": session, "reason": reason})


def balance(client, user, code):
    rows = client.get("/api/leave/balances/me", headers=auth(user)).json()
    return next(r for r in rows if r["leave_type"]["code"] == code)


def test_full_leave_lifecycle_with_balance(client, db, org, leave_types, frozen):
    emp, lead = org["emp"], org["lead"]
    # Thu 11 – Mon 15 Dec = 3 working days (weekend skipped)
    res = apply(client, emp, leave_types["CL"].id, "2025-12-11", "2025-12-15")
    assert res.status_code == 201, res.text
    req = res.json()
    assert Decimal(req["days"]) == 3 and req["status"] == "PENDING"
    b = balance(client, emp, "CL")
    assert Decimal(b["pending"]) == 3 and Decimal(b["available"]) == 5 and Decimal(b["used"]) == 0

    # Manager was notified
    assert db.query(Notification).filter_by(user_id=lead.id).count() == 1
    pending = client.get("/api/leave/pending", headers=auth(lead)).json()
    assert [p["id"] for p in pending] == [req["id"]] and pending[0]["is_direct_report"] is True

    res = client.post(f"/api/leave/requests/{req['id']}/approve", headers=auth(lead), json={"comment": "Enjoy"})
    assert res.status_code == 200 and res.json()["status"] == "APPROVED"
    b = balance(client, emp, "CL")
    assert Decimal(b["used"]) == 3 and Decimal(b["pending"]) == 0 and Decimal(b["available"]) == 5
    assert db.query(Notification).filter_by(user_id=emp.id).count() == 1

    # Cancel future approved leave restores balance
    res = client.post(f"/api/leave/requests/{req['id']}/cancel", headers=auth(emp))
    assert res.status_code == 200 and res.json()["status"] == "CANCELLED"
    assert Decimal(balance(client, emp, "CL")["available"]) == 8


def test_half_day_leave(client, org, leave_types, frozen):
    res = apply(client, org["emp"], leave_types["SL"].id, "2025-12-11", half_day=True, session="FIRST_HALF")
    assert res.status_code == 201 and Decimal(res.json()["days"]) == Decimal("0.5")
    # The other half of the same day is allowed, the same half is not.
    assert apply(client, org["emp"], leave_types["SL"].id, "2025-12-11", half_day=True,
                 session="SECOND_HALF").status_code == 201
    assert apply(client, org["emp"], leave_types["SL"].id, "2025-12-11", half_day=True,
                 session="FIRST_HALF").status_code == 409


def test_half_day_requires_single_date_and_session(client, org, leave_types, frozen):
    assert apply(client, org["emp"], leave_types["CL"].id, "2025-12-11", "2025-12-12",
                 half_day=True, session="FIRST_HALF").status_code == 422
    assert apply(client, org["emp"], leave_types["CL"].id, "2025-12-11", half_day=True).status_code == 422


def test_half_day_not_allowed_for_type(client, org, leave_types, frozen):
    res = apply(client, org["emp"], leave_types["EL"].id, "2025-12-11", half_day=True, session="FIRST_HALF")
    assert res.status_code == 400


def test_overlapping_leave_rejected(client, org, leave_types, frozen):
    assert apply(client, org["emp"], leave_types["CL"].id, "2025-12-11", "2025-12-12").status_code == 201
    assert apply(client, org["emp"], leave_types["SL"].id, "2025-12-12").status_code == 409


def test_insufficient_balance(client, org, leave_types, frozen):
    res = apply(client, org["emp"], leave_types["SL"].id, "2025-12-11", "2025-12-22")  # 8 working days > 6
    assert res.status_code == 400 and "Not enough" in res.json()["detail"]


def test_pending_requests_count_against_balance(client, org, leave_types, frozen):
    assert apply(client, org["emp"], leave_types["SL"].id, "2025-12-11", "2025-12-17").status_code == 201  # 5 days
    res = apply(client, org["emp"], leave_types["SL"].id, "2025-12-18", "2025-12-19")  # 2 more > 1 left
    assert res.status_code == 400


def test_weekend_only_leave_rejected(client, org, leave_types, frozen):
    assert apply(client, org["emp"], leave_types["CL"].id, "2025-12-13", "2025-12-14").status_code == 400


def test_holidays_are_not_counted(client, db, org, leave_types, frozen):
    db.add(Holiday(date=__import__("datetime").date(2025, 12, 25), name="Christmas"))
    db.commit()
    res = apply(client, org["emp"], leave_types["CL"].id, "2025-12-24", "2025-12-26")
    assert Decimal(res.json()["days"]) == 2


def test_cross_year_leave_rejected(client, org, leave_types, frozen):
    assert apply(client, org["emp"], leave_types["CL"].id, "2025-12-31", "2026-01-01").status_code == 400


def test_only_chain_managers_can_approve(client, org, leave_types, frozen):
    req_id = apply(client, org["emp"], leave_types["CL"].id, "2025-12-11").json()["id"]
    assert client.post(f"/api/leave/requests/{req_id}/approve", headers=auth(org["emp2"]), json={}).status_code == 403
    assert client.post(f"/api/leave/requests/{req_id}/approve", headers=auth(org["other_mgr"]), json={}).status_code == 403
    assert client.get("/api/leave/pending", headers=auth(org["other_mgr"])).json() == []
    # Skip-level manager (e.g. when the direct manager is on leave) can approve.
    pending = client.get("/api/leave/pending", headers=auth(org["head"])).json()
    assert pending[0]["is_direct_report"] is False
    assert client.post(f"/api/leave/requests/{req_id}/approve", headers=auth(org["head"]), json={}).status_code == 200


def test_cannot_approve_own_leave(client, org, leave_types, frozen):
    req_id = apply(client, org["hr"], leave_types["CL"].id, "2025-12-11").json()["id"]
    res = client.post(f"/api/leave/requests/{req_id}/approve", headers=auth(org["hr"]), json={})
    assert res.status_code == 403
    assert all(p["id"] != req_id for p in client.get("/api/leave/pending", headers=auth(org["hr"])).json())
    # Another admin can.
    assert client.post(f"/api/leave/requests/{req_id}/approve", headers=auth(org["superadmin"]), json={}).status_code == 200


def test_reject_requires_comment_and_cannot_decide_twice(client, org, leave_types, frozen):
    req_id = apply(client, org["emp"], leave_types["CL"].id, "2025-12-11").json()["id"]
    assert client.post(f"/api/leave/requests/{req_id}/reject", headers=auth(org["lead"]), json={}).status_code == 400
    res = client.post(f"/api/leave/requests/{req_id}/reject", headers=auth(org["lead"]), json={"comment": "Release week"})
    assert res.status_code == 200 and res.json()["status"] == "REJECTED"
    assert client.post(f"/api/leave/requests/{req_id}/approve", headers=auth(org["lead"]), json={}).status_code == 409
    assert Decimal(balance(client, org["emp"], "CL")["available"]) == 8


def test_employee_cannot_access_approval_queue(client, org, frozen):
    assert client.get("/api/leave/pending", headers=auth(org["emp"])).status_code == 403
    assert client.get("/api/wfh/pending", headers=auth(org["emp"])).status_code == 403


def test_cannot_cancel_someone_elses_leave(client, org, leave_types, frozen):
    req_id = apply(client, org["emp"], leave_types["CL"].id, "2025-12-11").json()["id"]
    assert client.post(f"/api/leave/requests/{req_id}/cancel", headers=auth(org["emp2"])).status_code == 404


def test_hr_sets_balance(client, db, org, leave_types, frozen):
    res = client.put(f"/api/leave/balances/{org['emp'].id}/{leave_types['CL'].id}", headers=auth(org["hr"]),
                     json={"allocated": 10})
    assert res.status_code == 200
    assert Decimal(balance(client, org["emp"], "CL")["allocated"]) == 10
    assert client.put(f"/api/leave/balances/{org['emp'].id}/{leave_types['CL'].id}", headers=auth(org["lead"]),
                      json={"allocated": 99}).status_code == 403


def test_team_calendar_scoped(client, org, leave_types, frozen):
    apply(client, org["emp"], leave_types["CL"].id, "2025-12-11")
    apply(client, org["outsider"], leave_types["CL"].id, "2025-12-11")
    lead_view = client.get("/api/leave/calendar", headers=auth(org["lead"]), params={"month": "2025-12"}).json()
    assert {e["user"]["full_name"] for e in lead_view if e["user"]} == {"Eve Employee"}
    hr_view = client.get("/api/leave/calendar", headers=auth(org["hr"]), params={"month": "2025-12"}).json()
    assert len([e for e in hr_view if e["kind"] == "LEAVE"]) == 2
    own = client.get("/api/leave/calendar", headers=auth(org["emp2"]), params={"month": "2025-12"}).json()
    assert own == []


# ---------------- WFH ----------------

def wfh(client, user, dates, reason="Plumber visit"):
    return client.post("/api/wfh/requests", headers=auth(user), json={"dates": dates, "reason": reason})


def test_wfh_request_approve_then_remote_check_in_end_to_end(client, db, office, org, frozen):
    """The definition-of-done flow: request -> manager approves -> check in from home."""
    emp, lead = org["emp"], org["lead"]
    far_lat, far_lng = north_of_office(25_000)
    remote = {"position": {"latitude": far_lat, "longitude": far_lng, "accuracy_m": 10}, "location_consent": True}

    assert client.post("/api/attendance/check-in", headers=auth(emp), json=remote).status_code == 403

    res = wfh(client, emp, ["2025-12-10", "2025-12-12"])
    assert res.status_code == 201
    req_id = res.json()["id"]
    # Pending is not enough
    assert client.post("/api/attendance/check-in", headers=auth(emp), json=remote).status_code == 403

    assert client.post(f"/api/wfh/requests/{req_id}/approve", headers=auth(lead), json={}).status_code == 200
    today = client.get("/api/attendance/me/today", headers=auth(emp)).json()
    assert today["wfh_approved"] is True
    res = client.post("/api/attendance/check-in", headers=auth(emp), json=remote)
    assert res.status_code == 200 and res.json()["active_session"]["mode"] == "WFH"

    team = client.get("/api/attendance/team", headers=auth(lead)).json()
    assert next(r for r in team["rows"] if r["user"]["id"] == emp.id)["status"] == "WFH"


def test_wfh_rejects_past_weekend_and_duplicates(client, org, frozen):
    assert wfh(client, org["emp"], ["2025-12-09"]).status_code == 400   # past
    assert wfh(client, org["emp"], ["2025-12-13"]).status_code == 400   # Saturday
    assert wfh(client, org["emp"], ["2025-12-11"]).status_code == 201
    assert wfh(client, org["emp"], ["2025-12-11", "2025-12-12"]).status_code == 409


def test_wfh_conflicts_with_leave(client, org, leave_types, frozen):
    apply(client, org["emp"], leave_types["CL"].id, "2025-12-11")
    assert wfh(client, org["emp"], ["2025-12-11"]).status_code == 409


def test_wfh_reject_and_routing(client, org, frozen):
    req_id = wfh(client, org["emp"], ["2025-12-11"]).json()["id"]
    assert client.post(f"/api/wfh/requests/{req_id}/approve", headers=auth(org["other_mgr"]), json={}).status_code == 403
    res = client.post(f"/api/wfh/requests/{req_id}/reject", headers=auth(org["lead"]), json={"comment": "Client visit"})
    assert res.status_code == 200 and res.json()["status"] == "REJECTED"


def test_wfh_cancel(client, org, frozen):
    req_id = wfh(client, org["emp"], ["2025-12-11"]).json()["id"]
    assert client.post(f"/api/wfh/requests/{req_id}/cancel", headers=auth(org["emp2"])).status_code == 404
    assert client.post(f"/api/wfh/requests/{req_id}/cancel", headers=auth(org["emp"])).json()["status"] == "CANCELLED"
    assert wfh(client, org["emp"], ["2025-12-11"]).status_code == 201  # can re-request


def test_requests_from_person_without_manager_go_to_hr(client, db, org, leave_types, frozen):
    apply(client, org["head"], leave_types["CL"].id, "2025-12-11")
    assert db.query(Notification).filter_by(user_id=org["hr"].id).count() == 1
    assert db.query(Notification).filter_by(user_id=org["superadmin"].id).count() == 1

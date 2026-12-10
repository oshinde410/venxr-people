"""Badges (M4), expenses (M5), policies (M6), appraisals (M8) and goals (M9)."""
from app.models import Badge
from tests.conftest import auth

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
PDF = b"%PDF-1.4\n%test\n" + b"0" * 64


# ---------------- Expenses ----------------

def submit_expense(client, user, amount="450.50", receipt=("bill.png", PNG, "image/png")):
    return client.post("/api/expenses", headers=auth(user), data={
        "category": "TRAVEL", "amount": amount, "expense_date": "2025-12-09", "description": "Cab to client"},
        files={"receipt": receipt})


def test_expense_lifecycle(client, org, frozen):
    res = submit_expense(client, org["emp"])
    assert res.status_code == 201, res.text
    claim = res.json()
    assert claim["status"] == "SUBMITTED" and claim["has_receipt"]

    assert client.post(f"/api/expenses/{claim['id']}/mark-paid", headers=auth(org["hr"])).status_code == 409
    assert client.post(f"/api/expenses/{claim['id']}/approve", headers=auth(org["other_mgr"])).status_code == 403
    assert client.post(f"/api/expenses/{claim['id']}/approve", headers=auth(org["lead"])).json()["status"] == "APPROVED"
    assert client.post(f"/api/expenses/{claim['id']}/mark-paid", headers=auth(org["lead"])).status_code == 403
    assert client.post(f"/api/expenses/{claim['id']}/mark-paid", headers=auth(org["hr"])).json()["status"] == "PAID"

    rows = client.get("/api/expenses", headers=auth(org["hr"]), params={"month": "2025-12", "status": "PAID"}).json()
    assert len(rows) == 1
    csv_text = client.get("/api/expenses/export", headers=auth(org["hr"]), params={"month": "2025-12"}).text
    assert "Eve Employee" in csv_text and "450.50" in csv_text
    assert client.get("/api/expenses", headers=auth(org["lead"])).status_code == 403


def test_expense_reject_needs_reason(client, org, frozen):
    claim_id = submit_expense(client, org["emp"]).json()["id"]
    assert client.post(f"/api/expenses/{claim_id}/reject", headers=auth(org["lead"]), json={}).status_code == 422
    res = client.post(f"/api/expenses/{claim_id}/reject", headers=auth(org["lead"]), json={"reason": "No GST bill"})
    assert res.json()["status"] == "REJECTED" and res.json()["rejection_reason"] == "No GST bill"


def test_receipt_access_is_restricted(client, org, frozen):
    claim_id = submit_expense(client, org["emp"]).json()["id"]
    assert client.get(f"/api/expenses/{claim_id}/receipt", headers=auth(org["emp"])).content == PNG
    assert client.get(f"/api/expenses/{claim_id}/receipt", headers=auth(org["head"])).status_code == 200
    assert client.get(f"/api/expenses/{claim_id}/receipt", headers=auth(org["hr"])).status_code == 200
    assert client.get(f"/api/expenses/{claim_id}/receipt", headers=auth(org["emp2"])).status_code == 404
    assert client.get(f"/api/expenses/{claim_id}/receipt", headers=auth(org["other_mgr"])).status_code == 404


def test_receipt_upload_validation(client, org, frozen):
    assert submit_expense(client, org["emp"], receipt=("x.exe", b"MZ...", "application/octet-stream")).status_code == 400
    # Claims to be a PNG but is not.
    assert submit_expense(client, org["emp"], receipt=("x.png", b"not an image", "image/png")).status_code == 400
    assert submit_expense(client, org["emp"], amount="-5").status_code == 422


# ---------------- Badges ----------------

def make_badge(db):
    badge = Badge(name="Customer Hero", icon="trophy", description="Went the extra mile for a client")
    db.add(badge)
    db.commit()
    return badge


def test_manager_awards_badge_shows_in_feed_and_profile(client, db, org, frozen):
    badge = make_badge(db)
    res = client.post("/api/badges/award", headers=auth(org["lead"]),
                      json={"badge_id": badge.id, "recipient_id": org["emp"].id, "citation": "Saved the Acme launch"})
    assert res.status_code == 201 and res.json()["status"] == "AWARDED"
    assert len(client.get("/api/badges/feed", headers=auth(org["outsider"])).json()) == 1
    profile = client.get(f"/api/employees/{org['emp'].id}", headers=auth(org["outsider"])).json()
    assert profile["badges"][0]["badge_name"] == "Customer Hero"


def test_employee_nomination_needs_approval(client, db, org, frozen):
    badge = make_badge(db)
    res = client.post("/api/badges/award", headers=auth(org["emp2"]),
                      json={"badge_id": badge.id, "recipient_id": org["emp"].id, "citation": "Helped me debug for hours"})
    assert res.json()["status"] == "NOMINATED"
    assert client.get("/api/badges/feed", headers=auth(org["emp"])).json() == []
    nomination_id = res.json()["id"]
    assert client.post(f"/api/badges/nominations/{nomination_id}/approve",
                       headers=auth(org["other_mgr"])).status_code == 403
    assert client.post(f"/api/badges/nominations/{nomination_id}/approve",
                       headers=auth(org["lead"])).json()["status"] == "AWARDED"
    assert len(client.get("/api/badges/feed", headers=auth(org["emp"])).json()) == 1


def test_badge_rules(client, db, org, frozen):
    badge = make_badge(db)
    assert client.post("/api/badges/award", headers=auth(org["lead"]), json={
        "badge_id": badge.id, "recipient_id": org["lead"].id, "citation": "I am great at things"}).status_code == 400
    assert client.post("/api/badges", headers=auth(org["lead"]), json={
        "name": "X", "icon": "star", "description": "abc"}).status_code == 403
    assert client.post("/api/badges", headers=auth(org["hr"]), json={
        "name": "Innovator", "icon": "not-an-icon", "description": "abc"}).status_code == 400


# ---------------- Policies ----------------

def test_policy_publish_version_and_acknowledge(client, org, frozen):
    res = client.post("/api/policies", headers=auth(org["hr"]),
                      data={"title": "Leave Policy", "category": "Leave", "effective_date": "2025-04-01"},
                      files={"file": ("leave.pdf", PDF, "application/pdf")})
    assert res.status_code == 201, res.text
    policy = res.json()
    assert policy["current_version"]["version_no"] == 1

    res = client.post(f"/api/policies/{policy['id']}/versions", headers=auth(org["hr"]),
                      data={"effective_date": "2026-01-01", "change_note": "More earned leave"},
                      files={"file": ("leave_v2.pdf", PDF + b"v2", "application/pdf")})
    detail = res.json()
    assert detail["current_version"]["version_no"] == 2 and len(detail["versions"]) == 2  # old one kept

    found = client.get("/api/policies", headers=auth(org["emp"]), params={"q": "leave"}).json()
    assert len(found) == 1 and found[0]["acknowledged"] is False
    old_version_id = detail["versions"][1]["id"]
    assert client.get(f"/api/policies/versions/{old_version_id}/file", headers=auth(org["emp"])).content == PDF

    assert client.post(f"/api/policies/{policy['id']}/acknowledge", headers=auth(org["emp"])).json()["acknowledged"]
    report = client.get(f"/api/policies/{policy['id']}/acknowledgements", headers=auth(org["hr"])).json()
    assert [a["user"]["full_name"] for a in report["acknowledged"]] == ["Eve Employee"]


def test_only_admin_publishes_policies_and_only_pdfs(client, org, frozen):
    data = {"title": "Code of Conduct", "category": "Conduct", "effective_date": "2025-04-01"}
    assert client.post("/api/policies", headers=auth(org["lead"]), data=data,
                       files={"file": ("c.pdf", PDF, "application/pdf")}).status_code == 403
    assert client.post("/api/policies", headers=auth(org["hr"]), data=data,
                       files={"file": ("c.png", PNG, "image/png")}).status_code == 400


# ---------------- Appraisals ----------------

def test_appraisal_cycle_flow_and_visibility(client, org, frozen):
    res = client.post("/api/appraisals/cycles", headers=auth(org["hr"]), json={
        "name": "H2 2025", "period_start": "2025-07-01", "period_end": "2025-12-31", "rating_scale_max": 5,
        "participant_ids": [org["emp"].id, org["emp2"].id]})
    assert res.status_code == 201 and res.json()["participants"] == 2
    cycle_id = res.json()["id"]
    assert client.get("/api/appraisals/me", headers=auth(org["emp"])).json() == []  # draft is hidden
    assert client.post(f"/api/appraisals/cycles/{cycle_id}/open", headers=auth(org["hr"])).status_code == 200

    mine = client.get("/api/appraisals/me", headers=auth(org["emp"])).json()
    assert len(mine) == 1 and mine[0]["can_self_review"]
    appraisal_id = mine[0]["id"]

    # Colleague and other manager cannot see it
    assert client.get(f"/api/appraisals/{appraisal_id}", headers=auth(org["emp2"])).status_code == 404
    assert client.get(f"/api/appraisals/{appraisal_id}", headers=auth(org["other_mgr"])).status_code == 404

    # Manager cannot rate before self-review
    review = {"manager_review": "Consistently strong delivery this half.", "manager_rating": 4}
    assert client.post(f"/api/appraisals/{appraisal_id}/manager-review", headers=auth(org["lead"]),
                       json=review).status_code == 409
    res = client.post(f"/api/appraisals/{appraisal_id}/self-review", headers=auth(org["emp"]), json={
        "self_review": "Shipped the attendance module and mentored two interns.", "self_rating": 4})
    assert res.status_code == 200 and res.json()["status"] == "PENDING_MANAGER"
    # HR (no reporting line) cannot rate; manager can
    assert client.post(f"/api/appraisals/{appraisal_id}/manager-review", headers=auth(org["hr"]),
                       json=review).status_code == 403
    assert client.post(f"/api/appraisals/{appraisal_id}/manager-review", headers=auth(org["lead"]),
                       json={**review, "manager_rating": 9}).status_code == 400  # above scale
    assert client.post(f"/api/appraisals/{appraisal_id}/manager-review", headers=auth(org["lead"]),
                       json=review).json()["status"] == "COMPLETED"

    # Employee does not see the manager rating until the cycle closes
    assert client.get(f"/api/appraisals/{appraisal_id}", headers=auth(org["emp"])).json()["manager_rating"] is None
    client.post(f"/api/appraisals/cycles/{cycle_id}/close", headers=auth(org["hr"]))
    assert client.get(f"/api/appraisals/{appraisal_id}", headers=auth(org["emp"])).json()["manager_rating"] == 4


def test_only_admin_runs_cycles(client, org, frozen):
    assert client.post("/api/appraisals/cycles", headers=auth(org["lead"]), json={
        "name": "X cycle", "period_start": "2025-01-01", "period_end": "2025-06-30"}).status_code == 403


# ---------------- Goals ----------------

def test_goal_agreement_weightage_and_progress(client, org, frozen):
    res = client.post("/api/goals", headers=auth(org["emp"]), json={"title": "Ship GPS attendance", "weightage": 60})
    goal = res.json()
    assert res.status_code == 201 and goal["status"] == "PROPOSED"
    # Employee cannot agree to their own proposal; manager can.
    assert client.post(f"/api/goals/{goal['id']}/agree", headers=auth(org["emp"])).status_code == 403
    assert client.post(f"/api/goals/{goal['id']}/agree", headers=auth(org["lead"])).json()["status"] == "AGREED"

    assert client.post("/api/goals", headers=auth(org["lead"]), json={
        "user_id": org["emp"].id, "title": "Write docs", "weightage": 50}).status_code == 400  # 110% total
    res = client.post("/api/goals", headers=auth(org["lead"]), json={
        "user_id": org["emp"].id, "title": "Write docs", "weightage": 40})
    assert res.status_code == 201 and res.json()["can_agree"] is False
    assert client.post(f"/api/goals/{res.json()['id']}/agree", headers=auth(org["emp"])).status_code == 200

    assert client.post("/api/goals", headers=auth(org["other_mgr"]), json={
        "user_id": org["emp"].id, "title": "Not my report", "weightage": 1}).status_code == 403

    res = client.post(f"/api/goals/{goal['id']}/progress", headers=auth(org["emp"]),
                      json={"progress_pct": 100, "note": "Live on phones"})
    assert res.json()["status"] == "COMPLETED" and res.json()["updates"][0]["note"] == "Live on phones"
    assert len(client.get("/api/goals/team", headers=auth(org["head"])).json()) == 2
    assert client.get(f"/api/goals/user/{org['emp'].id}", headers=auth(org["emp2"])).status_code == 404

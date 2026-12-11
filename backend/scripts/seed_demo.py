"""Local DEMO data for development and UAT practice. Never run this against production.

Everyone here is fictional (example.com addresses). The demo office defaults to a
placeholder point — pass your own coordinates to test real GPS check-in at your desk:

    python -m scripts.seed_demo --lat 18.5204 --lng 73.8567 --radius 150

All demo accounts use the password printed at the end.
"""
import argparse
import hashlib
import sys
from pathlib import Path
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

import app.models  # noqa: F401
from app.config import Settings, get_settings
from app.database import SessionLocal
from app.enums import (
    AttendanceMode, BadgeAwardStatus, ClosedBy, ExpenseStatus, RequestStatus, Role, SessionStatus,
)
from app.models import (
    AttendanceSession, Badge, BadgeAward, Department, ExpenseClaim, Goal, LeaveRequest, LeaveType, Office,
    Organization, PolicyDocument, PolicyVersion, StoredFile, User, WfhDate, WfhRequest,
)
from app.security import hash_password
from app.services import clock
from scripts._common import ensure_defaults

DEMO_PASSWORD = "Demo@12345"
POLICY_ASSETS = Path(__file__).resolve().parent.parent / "assets" / "policies"

PEOPLE = [
    # key, name, role, designation, department, manager key
    ("admin", "Aarav Admin", Role.SUPER_ADMIN, "Super-admin (demo)", "Operations", None),
    ("hr", "Hema HR", Role.HR_ADMIN, "HR Manager (demo)", "People", "admin"),
    ("bh", "Bala Business", Role.MANAGER, "Business Head (demo)", "Leadership", None),
    ("eng_head", "Esha Engineering", Role.MANAGER, "Head of Engineering (demo)", "Engineering", "bh"),
    ("eng_lead", "Lakshya Lead", Role.MANAGER, "Team Lead (demo)", "Engineering", "eng_head"),
    ("dev1", "Dev One", Role.EMPLOYEE, "Software Engineer (demo)", "Engineering", "eng_lead"),
    ("dev2", "Diya Two", Role.EMPLOYEE, "Software Engineer (demo)", "Engineering", "eng_lead"),
    ("sales_head", "Sanjay Sales", Role.MANAGER, "Head of Sales (demo)", "Sales", "bh"),
    ("sales1", "Sara Seller", Role.EMPLOYEE, "Account Executive (demo)", "Sales", "sales_head"),
    ("sales2", "Rohan Rep", Role.EMPLOYEE, "Account Executive (demo)", "Sales", "sales_head"),
]


def demo_password(settings: Settings) -> str:
    if settings.is_production:
        if not settings.demo_mode:
            sys.exit("Refusing to load demo data in production unless DEMO_MODE=true.")
        if len(settings.demo_password) < 12:
            sys.exit("Set DEMO_PASSWORD to at least 12 characters before enabling production demo mode.")
        return settings.demo_password
    return settings.demo_password or DEMO_PASSWORD


def demo_seed_exists(db: Session) -> bool:
    demo_emails = {f"{key.replace('_', '.')}@example.com" for key, *_ in PEOPLE}
    existing_emails = set(db.scalars(select(User.email)))
    if demo_emails.issubset(existing_emails):
        return True
    if existing_emails:
        sys.exit("Refusing to load demo data into a non-empty database. Use a fresh demo-only database.")
    return False


def tiny_pdf(title: str, lines: list[str]) -> bytes:
    """A minimal valid one-page PDF with some text, so the demo has real documents to open."""
    text_ops = ["BT", "/F1 18 Tf", "72 760 Td", f"({title}) Tj", "/F1 11 Tf"]
    for line in lines:
        safe = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        text_ops += ["0 -22 Td", f"({safe}) Tj"]
    text_ops.append("ET")
    stream = "\n".join(text_ops).encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 842] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def store_file(db, owner, name, content_type, data) -> StoredFile:
    f = StoredFile(owner_id=owner.id, filename=name, content_type=content_type, size_bytes=len(data),
                   sha256=hashlib.sha256(data).hexdigest(), data=data)
    db.add(f)
    db.flush()
    return f


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--lat", type=float, default=18.5204, help="Demo office latitude")
    parser.add_argument("--lng", type=float, default=73.8567, help="Demo office longitude")
    parser.add_argument("--radius", type=int, default=150, help="Demo geofence radius in metres")
    args = parser.parse_args()

    settings = get_settings()
    password = demo_password(settings)

    from alembic import command
    from alembic.config import Config
    command.upgrade(Config(str(Path(__file__).resolve().parent.parent / "alembic.ini")), "head")
    with SessionLocal() as db:
        organization = db.get(Organization, 1)
        if organization is None:
            sys.exit("The default Venxr organization was not created by migrations.")
        db.info["tenant_id"] = organization.id
        if demo_seed_exists(db):
            print("Demo data is already present; skipping seed.")
            return

        ensure_defaults(db)
        today = clock.today_local(db)
        tz = clock.company_tz(db)
        password_hash = hash_password(password)

        departments: dict[str, Department] = {}
        users: dict[str, User] = {}
        for key, name, role, designation, dept_name, _ in PEOPLE:
            if dept_name not in departments:
                departments[dept_name] = Department(name=dept_name)
                db.add(departments[dept_name])
                db.flush()
            users[key] = User(email=f"{key.replace('_', '.')}@example.com", full_name=name, role=role,
                              designation=designation, department_id=departments[dept_name].id,
                              joining_date=date(2024, 4, 1), password_hash=password_hash, must_change_password=False)
            db.add(users[key])
        db.flush()
        for key, *_rest, manager_key in PEOPLE:
            users[key].manager_id = users[manager_key].id if manager_key else None

        office = Office(name="Venh Technologies Pvt Ltd (Venxr), 1002, 10th Floor, Yashada Business Zone, Baner, Pune, Maharashtra 411045, India", address="Set real address in Settings",
                        latitude=args.lat, longitude=args.lng, radius_m=args.radius)
        db.add(office)
        db.flush()

        # A week of past attendance for a few people (weekdays only).
        for key in ("dev1", "dev2", "eng_lead", "sales1"):
            for back in range(1, 8):
                day = today - timedelta(days=back)
                if day.isoweekday() > 5:
                    continue
                start = datetime.combine(day, time(9, 30 + back), tz)
                end = start + timedelta(hours=8, minutes=15 * (back % 3))
                db.add(AttendanceSession(user_id=users[key].id, work_date=day, mode=AttendanceMode.OFFICE,
                                         status=SessionStatus.COMPLETED, office_id=office.id, check_in_at=start,
                                         check_out_at=end, check_in_distance_m=25.0, closed_by=ClosedBy.USER))

        types = {t.code: t for t in db.scalars(select(LeaveType))}
        next_week = today + timedelta(days=(7 - today.weekday()))  # next Monday
        db.add(LeaveRequest(user_id=users["dev1"].id, leave_type_id=types["CL"].id, start_date=next_week,
                            end_date=next_week + timedelta(days=1), days=Decimal(2), reason="Sister's wedding"))
        db.add(LeaveRequest(user_id=users["sales1"].id, leave_type_id=types["SL"].id, start_date=next_week,
                            end_date=next_week, half_day=True, half_day_session="FIRST_HALF", days=Decimal("0.5"),
                            reason="Doctor appointment"))
        wfh = WfhRequest(user_id=users["dev2"].id, reason="Internet installation at home",
                         status=RequestStatus.APPROVED, approver_id=users["eng_lead"].id,
                         decided_at=clock.now_utc())
        if today.isoweekday() <= 5:
            wfh.dates.append(WfhDate(user_id=users["dev2"].id, date=today))
        wfh.dates.append(WfhDate(user_id=users["dev2"].id, date=next_week + timedelta(days=2)))
        db.add(wfh)
        pending_wfh = WfhRequest(user_id=users["sales2"].id, reason="Client calls from home")
        pending_wfh.dates.append(WfhDate(user_id=users["sales2"].id, date=next_week + timedelta(days=3)))
        db.add(pending_wfh)

        badges = {b.name: b for b in db.scalars(select(Badge))}
        db.add(BadgeAward(badge_id=badges["Customer Champion"].id, recipient_id=users["sales1"].id,
                          given_by_id=users["sales_head"].id, citation="Closed the pilot with a key demo client.",
                          status=BadgeAwardStatus.AWARDED, decided_by_id=users["sales_head"].id,
                          decided_at=clock.now_utc()))
        db.add(BadgeAward(badge_id=badges["Rocket Launch"].id, recipient_id=users["dev1"].id,
                          given_by_id=users["eng_head"].id, citation="Shipped the attendance API ahead of schedule.",
                          status=BadgeAwardStatus.AWARDED, decided_by_id=users["eng_head"].id,
                          decided_at=clock.now_utc()))

        receipt = store_file(db, users["dev1"], "receipt.pdf", "application/pdf",
                             tiny_pdf("Cab receipt (demo)", ["Amount: Rs 450.00", "Trip: Office to client site"]))
        db.add(ExpenseClaim(user_id=users["dev1"].id, category="TRAVEL", amount=Decimal("450.00"),
                            expense_date=today - timedelta(days=2), description="Cab to client workshop",
                            receipt_file_id=receipt.id, status=ExpenseStatus.SUBMITTED))

        for title, category, filename, pdf_data in [
            ("Leave Policy (demo)", "Leave", "Employee_Leave_Policy_Venxr.pdf",
             (POLICY_ASSETS / "Employee_Leave_Policy_Venxr.pdf").read_bytes()),
            ("Work From Home Policy (demo)", "WFH", "WFH_Policy_Venxr.pdf",
             (POLICY_ASSETS / "WFH_Policy_Venxr.pdf").read_bytes()),
            ("Code of Conduct (demo)", "Conduct", "conduct.pdf",
             tiny_pdf("Code of Conduct (demo)", ["Be respectful. Be honest. Protect client data."])),
        ]:
            pdf = store_file(db, users["hr"], filename, "application/pdf", pdf_data)
            policy = PolicyDocument(title=title, category=category, description="Demo document for testing.")
            policy.versions.append(PolicyVersion(version_no=1, file_id=pdf.id, effective_date=date(today.year, 1, 1),
                                                 change_note="Initial version", uploaded_by_id=users["hr"].id))
            db.add(policy)

        db.add(Goal(user_id=users["dev1"].id, title="Ship GPS attendance to all employees", weightage=50,
                    progress_pct=60, status="AGREED", created_by_id=users["eng_lead"].id,
                    agreed_by_id=users["dev1"].id, agreed_at=clock.now_utc()))
        db.add(Goal(user_id=users["dev1"].id, title="Reduce API p95 latency below 300 ms", weightage=30,
                    created_by_id=users["dev1"].id))
        db.commit()

    print("Demo data loaded. All listed accounts use the configured demo password.")
    if not settings.is_production:
        print(f"Local demo password: {password}")
    for key, name, role, *_ in PEOPLE:
        print(f"  {key.replace('_', '.')}@example.com  {role:<12} {name}")
    print(f"Demo office at ({args.lat}, {args.lng}) radius {args.radius} m - change it in Settings > Offices.")


if __name__ == "__main__":
    main()

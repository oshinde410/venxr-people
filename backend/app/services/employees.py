"""Creating employees and importing them from CSV (shared by the API and the CLI)."""
import csv
import io
from datetime import date

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.enums import ADMIN_ROLES, Role
from app.models import Department, Organization, User
from app.schemas.employees import ImportResult, ImportRowResult
from app.security import generate_temp_password, hash_password
from app.services import hierarchy
from app.services.notify import audit
from app.services.email import EmailDeliveryError, send_employee_credentials
from app.services.organizations import organization_email_domains

CSV_COLUMNS = [
    "email", "full_name", "designation", "department", "manager_email", "role",
    "joining_date", "birth_date", "phone",
]


def check_email_domain(db: Session, email: str) -> None:
    tenant_id = db.info.get("tenant_id")
    organization = db.get(Organization, tenant_id) if tenant_id is not None else None
    allowed_domains = organization_email_domains(organization) if organization else ()
    domain = email.lower().rsplit("@", 1)[-1]
    if allowed_domains and domain not in allowed_domains:
        domains = " or ".join(f"@{allowed}" for allowed in allowed_domains)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Only {domains} email addresses can be added")


def check_role_change_allowed(actor: User, new_role: Role, target: User | None = None) -> None:
    """Only a Super-admin may grant or remove admin-level access."""
    touches_admin = new_role in ADMIN_ROLES or (target is not None and target.role in ADMIN_ROLES)
    if touches_admin and actor.role != Role.SUPER_ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only a Super-admin can grant or change admin access")


def find_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.email) == email.lower()))


def get_or_create_department(db: Session, name: str | None) -> Department | None:
    name = (name or "").strip()
    if not name:
        return None
    dept = db.scalar(select(Department).where(func.lower(Department.name) == name.lower()))
    if dept is None:
        dept = Department(name=name)
        db.add(dept)
        db.flush()
    return dept


def create_employee(db: Session, actor: User | None, *, email: str, full_name: str, role: Role = Role.EMPLOYEE,
                    designation: str | None = None, department_id: int | None = None,
                    joining_date: date | None = None, phone: str | None = None,
                    birth_date: date | None = None,
                    password: str | None = None) -> tuple[User, str]:
    email = email.strip().lower()
    check_email_domain(db, email)
    if find_by_email(db, email):
        raise HTTPException(status.HTTP_409_CONFLICT, f"An employee with email {email} already exists")
    temp_password = password or generate_temp_password()
    user = User(email=email, full_name=full_name.strip(), role=role, designation=designation,
                department_id=department_id, joining_date=joining_date, birth_date=birth_date, phone=phone,
                password_hash=hash_password(temp_password), must_change_password=True)
    db.add(user)
    db.flush()
    audit(db, actor, "employee.created", "user", user.id, {"email": email, "role": role})
    return user, temp_password


def import_csv(db: Session, actor: User, content: bytes) -> ImportResult:
    """Two passes: create/update everyone, then wire up reporting lines.

    Runs in a single transaction — if any row fails validation, nothing is saved.
    """
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The CSV must be UTF-8 encoded")
    reader = csv.DictReader(io.StringIO(text))
    headers = [h.strip().lower() for h in (reader.fieldnames or [])]
    missing = {"email", "full_name"} - set(headers)
    if missing:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"CSV is missing required columns: {', '.join(sorted(missing))}")

    rows = [{(k or "").strip().lower(): (v or "").strip() for k, v in row.items()} for row in reader]
    if len(rows) > 2000:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "At most 2000 rows per import")

    results: list[ImportRowResult] = []
    users_by_email: dict[str, User] = {}

    for index, row in enumerate(rows, start=2):  # row 1 is the header
        email = row.get("email", "").lower()
        try:
            if not email or "@" not in email:
                raise ValueError("Missing or invalid email")
            if not row.get("full_name"):
                raise ValueError("Missing full_name")
            role = Role(row["role"].upper()) if row.get("role") else Role.EMPLOYEE
            joining = date.fromisoformat(row["joining_date"]) if row.get("joining_date") else None
            birth_date = date.fromisoformat(row["birth_date"]) if row.get("birth_date") else None
            if birth_date and birth_date > date.today():
                raise ValueError("Birth date cannot be in the future")
            check_role_change_allowed(actor, role)
            dept = get_or_create_department(db, row.get("department"))
            existing = find_by_email(db, email)
            if existing:
                existing.full_name = row["full_name"]
                existing.designation = row.get("designation") or existing.designation
                existing.department_id = dept.id if dept else existing.department_id
                existing.joining_date = joining or existing.joining_date
                existing.birth_date = birth_date or existing.birth_date
                existing.phone = row.get("phone") or existing.phone
                if row.get("role"):
                    check_role_change_allowed(actor, role, existing)
                    existing.role = role
                users_by_email[email] = existing
                results.append(ImportRowResult(row=index, email=email, status="updated"))
            else:
                user, temp = create_employee(
                    db, actor, email=email, full_name=row["full_name"], role=role,
                    designation=row.get("designation") or None, department_id=dept.id if dept else None,
                    joining_date=joining, birth_date=birth_date, phone=row.get("phone") or None)
                users_by_email[email] = user
                results.append(ImportRowResult(row=index, email=email, status="created", temporary_password=temp))
        except (ValueError, HTTPException) as exc:
            message = exc.detail if isinstance(exc, HTTPException) else str(exc)
            results.append(ImportRowResult(row=index, email=email or "?", status="error", message=str(message)))

    # Second pass: reporting lines (managers may appear later in the file than their reports).
    by_row = {r.row: r for r in results}
    for index, row in enumerate(rows, start=2):
        manager_email = row.get("manager_email", "").lower()
        email = row.get("email", "").lower()
        if by_row[index].status == "error" or email not in users_by_email:
            continue
        user = users_by_email[email]
        try:
            manager = None
            if manager_email:
                manager = users_by_email.get(manager_email) or find_by_email(db, manager_email)
                if manager is None:
                    raise ValueError(f"Manager {manager_email} not found")
            hierarchy.set_manager(db, user, manager)
            db.flush()
        except (ValueError, HTTPException) as exc:
            message = exc.detail if isinstance(exc, HTTPException) else str(exc)
            by_row[index].status, by_row[index].message, by_row[index].temporary_password = "error", str(message), None

    errors = sum(1 for r in results if r.status == "error")
    if errors:
        db.rollback()
        for r in results:
            r.temporary_password = None
            if r.status != "error":
                r.status, r.message = "skipped", "Not saved because other rows have errors"
        return ImportResult(created=0, updated=0, errors=errors, rows=results)

    audit(db, actor, "employee.imported", "user", None, {"rows": len(rows)})
    db.commit()
    for result in results:
        if result.status != "created":
            continue
        employee = users_by_email[result.email]
        try:
            send_employee_credentials(db, employee, result.temporary_password or "")
            result.email_sent = True
        except EmailDeliveryError as exc:
            result.email_sent = False
            result.message = str(exc)
    return ImportResult(created=sum(r.status == "created" for r in results),
                        updated=sum(r.status == "updated" for r in results), errors=0, rows=results)

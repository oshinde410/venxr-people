"""First-run setup for a real deployment. Safe to run more than once.

Creates company settings, default leave types and badges, and the first Super-admin.
Real employees are then added through the app (Employees -> Import CSV) and the real
office location is set by the Super-admin under Settings -> Offices.

Usage:
    python -m scripts.bootstrap --email admin@venxr.com --name "Full Name"
"""
import argparse

from app.database import SessionLocal
from app.enums import Role
from app.models import Organization
from app.services.employees import create_employee, find_by_email
from scripts._common import ensure_defaults


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--email", required=True, help="Work email of the first Super-admin")
    parser.add_argument("--name", required=True, help="Full name of the first Super-admin")
    args = parser.parse_args()

    with SessionLocal() as db:
        organization = db.get(Organization, 1)
        if organization is None:
            raise SystemExit("Run database migrations before bootstrapping the first admin.")
        db.info["tenant_id"] = organization.id
        created = ensure_defaults(db)
        existing = find_by_email(db, args.email)
        if existing:
            print(f"Super-admin {existing.email} already exists; nothing to do for the account.")
        else:
            user, temp_password = create_employee(db, None, email=args.email, full_name=args.name,
                                                  role=Role.SUPER_ADMIN)
            print(f"Created Super-admin {user.email}")
            print(f"Temporary password (shown once, must be changed at first login): {temp_password}")
        db.commit()
        for item in created:
            print(f"Created {item}")
        print("Done. Next: log in, set the office geofence, then import employees from CSV.")


if __name__ == "__main__":
    main()

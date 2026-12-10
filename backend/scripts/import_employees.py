"""Import employees from a CSV file (same format as the in-app import).

Columns: email, full_name, designation, department, manager_email, role, joining_date, phone
Usage:
    python -m scripts.import_employees people.csv --as admin@venxr.com [--passwords-out passwords.csv]

Temporary passwords are written to --passwords-out (if given) so they can be handed out
privately. Delete that file once everyone has logged in.
"""
import argparse
import csv
import sys
from pathlib import Path

from app.database import SessionLocal
from app.services.employees import find_by_email, import_csv


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("csv_path")
    parser.add_argument("--as", dest="actor_email", required=True, help="Email of the admin doing the import")
    parser.add_argument("--passwords-out", help="Where to write new accounts' temporary passwords")
    args = parser.parse_args()

    with SessionLocal() as db:
        actor = find_by_email(db, args.actor_email)
        if actor is None or not actor.is_admin:
            sys.exit(f"{args.actor_email} is not an admin account")
        result = import_csv(db, actor, Path(args.csv_path).read_bytes())

    for row in result.rows:
        if row.status == "error":
            print(f"row {row.row} {row.email}: ERROR {row.message}")
    print(f"created={result.created} updated={result.updated} errors={result.errors}")
    if result.errors:
        sys.exit("Nothing was saved. Fix the errors above and run again.")
    if args.passwords_out:
        with open(args.passwords_out, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["email", "temporary_password"])
            for row in result.rows:
                if row.temporary_password:
                    writer.writerow([row.email, row.temporary_password])
        print(f"Temporary passwords written to {args.passwords_out}")


if __name__ == "__main__":
    main()

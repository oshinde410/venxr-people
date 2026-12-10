# Venxr People — Handoff Notes

Status snapshot for whoever (human or AI agent) continues this work.
The source of truth for requirements is the assignment PDF `Venxr_Internship_Assignment_HR_App_v1_3.pdf` (Build Venxr People: M0–M9, four roles, Friday go-live, Appendix A design theme).

**Priority order (from the brief):** M0 auth/roles → **M1 GPS attendance (highest)** → M2 leave → M3 WFH → M4–M9. A small app that works beats a large one that doesn't.

---

## 1. Where things stand

| Area | State |
|---|---|
| Backend (FastAPI), all modules M0–M9 | **Done**; 97 earlier tests passed on SQLite and PostgreSQL; current full suite passes on SQLite |
| Alembic migration | **Done**; upgrade/downgrade/`alembic check` verified on PostgreSQL and SQLite |
| Setup scripts (bootstrap, CSV import, demo seed) | **Done**, smoke-tested |
| Frontend (React/Vite PWA) | **Complete, committed and built**; role/admin UI and local demo flows smoke-tested |
| Docs (README, architecture, API, guides) | **Written and committed** |
| Deployment config | **Dockerfile, `.dockerignore` and Render staging blueprint written**; image not built here (Docker unavailable) |
| Deployment | User attempted Render deployment; the last reported startup failure was an unresolved Postgres hostname before Uvicorn started |
| Real-phone GPS testing | **Not done**; user has a real Android/iPhone available to run the checklist after HTTPS deploy |

Git: repo was created inside `venxr/` (the parent `C:\` is also a git repo — never commit there). Branch `main`.

```
7a2082f Add project documentation and deployment configuration
07b5dbb Complete React PWA frontend and admin screens
2569b02 Badges, expenses, policies, appraisals, goals; Alembic migration; setup scripts
b4468d4 Leave and WFH workflows with balances, routing and team calendar
83bbdaf Backend foundation: auth, roles, employees, org hierarchy and GPS attendance
```

---

## 2. Architecture decisions (and why)

- **Single origin deployment.** FastAPI serves `/api/*` *and* the built React app (`frontend` builds into `backend/static/`, served by a SPA catch-all in `app/main.py`). One HTTPS URL → geolocation works (needs secure context), no CORS, no iOS third-party-cookie problems, one service to keep alive on Friday.
- **Stack:** FastAPI + SQLAlchemy 2.1 + Alembic + Pydantic v2; PostgreSQL in production, SQLite for local dev/tests (same models/migration). Python **3.12** (`py -3.12`; the `python` on PATH is MSYS2 and can't install wheels — don't use it for the venv).
- **Auth:** email + password (Argon2), JWT bearer in `localStorage` (12 h). Tokens carry `tv` = `users.token_version`; logout / password change / deactivation increments it → all old tokens revoked. New users get a temp password and `must_change_password=True`; the server returns `403 PASSWORD_CHANGE_REQUIRED` on every endpoint except `/auth/me`, `/auth/change-password`, `/auth/logout`. OTP/Google sign-in from the brief was **not** done (no mail service) — document as a trade-off.
- **RBAC on the server only** (`app/deps.py`: `require_admin`, `require_super_admin`, `require_manager_or_admin`) plus hierarchy checks in `app/services/hierarchy.py`. Rules: admins see everyone; a manager sees/approves direct **and indirect** reports (covers "manager on leave"); nobody approves their own request; only Super-admin grants/changes admin roles; only Super-admin configures offices/settings; HR cannot *rate* in appraisals (only the person's manager chain — per the matrix).
- **Org hierarchy = adjacency list** (`users.manager_id`), cycle prevention in `hierarchy.would_create_cycle`. Assigning someone a report auto-promotes an EMPLOYEE to MANAGER. Can't deactivate someone who still has direct reports.
- **Profile fields live on `users`** (no separate employee_profiles table).
- **GPS attendance (`app/services/attendance.py`, `geofence.py`):**
  - Server computes Haversine distance itself; check-in only if `distance <= radius` (boundary inside) and GPS accuracy ≤ `company_settings.max_gps_accuracy_m` (default 150 m). Client never says "I'm inside".
  - One ACTIVE session per user enforced by a **partial unique index** (`status='ACTIVE'`); double-tap race → 409.
  - Multiple sessions per day allowed (lunch); minutes always derived from timestamps (never an incremented counter).
  - Work date computed in company timezone (Asia/Kolkata default).
  - **Forgot to check out:** an ACTIVE session from a past day becomes `MISSED_CHECKOUT` (counts 0 min, no fabricated time). Employee files a **regularisation** request; manager approval sets the real check-out (`closed_by=REGULARISATION`, audited). Can also request a whole missed day.
  - Check-out allowed anywhere; location stored if available, otherwise `DENIED`/`UNAVAILABLE` recorded.
  - **Approved WFH** (verified server-side for *today*) → check-in from anywhere, **no coordinates stored** (privacy). Pending/rejected WFH doesn't unlock. If a WFH person is actually inside the geofence it records OFFICE.
  - Approved **full-day leave** blocks check-in (409 `ON_LEAVE`); half-day doesn't.
  - Errors return `{"detail": {"code": ..., "message": ...}}` (codes: `OUTSIDE_GEOFENCE`, `LOW_ACCURACY`, `LOCATION_REQUIRED`, `CONSENT_REQUIRED`, `ALREADY_CHECKED_IN`, `NOT_CHECKED_IN`, `MISSED_CHECKOUT`, `ON_LEAVE`, `NO_OFFICE_CONFIGURED`, `INVALID_COORDINATES`).
  - Location consent stored on `users.location_consent_at` (give/withdraw endpoints). Team views and CSV export **never return coordinates**.
- **Leave:** `available = allocated − used − pending` (pending computed live, never stored). `used` changes only on approve / cancel-approved. Weekends (configurable) and `holidays` excluded. Half-day = single date + FIRST/SECOND_HALF; two different halves same day allowed. No overlap with own pending/approved leave or full-day vs WFH. Leave can't cross calendar years (must split). Reject needs a comment.
- **WFH:** one request = one or more dates (`wfh_dates` table), future working days only, ≤90 days ahead.
- **Files** (receipts, policy PDFs, photos) are stored **in the DB** (`stored_files.data`) because free hosts have ephemeral disks. Magic-byte validation, size limits, access checked per endpoint (receipts: owner, manager chain, admin; others get 404).
- **Row locks** use `with_for_update={"of": Model}` — PostgreSQL rejects `FOR UPDATE` on outer-joined eager loads (bug found & fixed by testing on real Postgres).
- `users` ↔ `stored_files` FK cycle: `stored_files.owner_id` uses `use_alter`; the migration was hand-edited to add/drop that FK in batch mode at the end/start.
- Notifications are in-app only (table `notifications`); audit log in `audit_logs` for sensitive actions.
- Login rate limit is in-memory (10 / 5 min per IP+email) — fine for a single instance only.
- PWA: `vite-plugin-pwa`; service worker precaches only the app shell; `/api` is denylisted and **never cached** (no HR data/tokens/locations in caches).

---

## 3. File map

### Backend (`backend/`) — committed
```
app/config.py            settings from env (.env.example documents them); prod requires JWT_SECRET ≥32 chars
app/database.py          engine, Base, UTCDateTime type (always tz-aware UTC), get_db
app/enums.py             Role, statuses...
app/security.py          Argon2 + JWT
app/deps.py              current user, role guards
app/main.py              routers, security headers, 500 handler, SPA static serving, /api/health
app/models/              core.py (users, departments, offices, settings, holidays, notifications, audit, stored_files),
                         attendance.py, requests.py (leave/WFH), recognition.py, expenses.py, policies.py, performance.py
app/schemas/             common, auth, employees, admin, attendance, requests
app/services/            geofence, attendance, calendar, leave, hierarchy, approvals, employees (create + CSV import),
                         files, notify (notifications+audit), clock (tests monkeypatch now_utc), settings, ratelimit
app/routers/             auth, employees, organisation, admin (offices/settings/holidays/audit), notifications,
                         attendance, leave, wfh, badges, expenses, policies, appraisals, goals
alembic/                 env.py + versions/117107b95253_initial_schema.py
scripts/bootstrap.py     prod first run: python -m scripts.bootstrap --email X --name "Y" (prints temp password)
scripts/import_employees.py  python -m scripts.import_employees people.csv --as admin@x --passwords-out pw.csv
scripts/seed_demo.py     fictional demo data; production requires DEMO_MODE=true and DEMO_PASSWORD; skips a complete seed on restart
tests/                   conftest (frozen clock, org fixture), test_geofence, test_auth, test_attendance,
                         test_leave_wfh, test_modules, test_migrations
requirements.txt / requirements-dev.txt / pytest.ini / .env.example
```
~103 API paths; see `http://localhost:8000/api/docs` when running.

CSV import columns: `email,full_name,designation,department,manager_email,role,joining_date,phone` (all-or-nothing transaction, two-pass so managers can appear after reports).

### Frontend (`frontend/`) — committed and production-build verified
```
package.json             React 19, router 7, Axios, lucide-react, PDF.js; Vite 8, PWA plugin and Vitest
vite.config.js           /api proxy -> 127.0.0.1:8000, PWA config, production output to ../backend/static
src/main.jsx / App.jsx   fonts/styles/providers and complete role-gated route table
src/components/          shared UI, nav, attendance actions, PDF viewer, icons, toast and avatars
src/pages/               employee/manager/admin modules for all implemented API features
src/pages/admin/         Employees (incl. import/departments), LeaveSetup, Settings (incl. offices/holidays/audit)
src/utils/               date/time/money/status formatters and focused unit tests
```

---

## 4. Remaining work

The local implementation is built and its demo flows have been exercised. Last local validation:

- Backend: the full current test suite passes on SQLite; the earlier 97-test suite also passed on
  real PostgreSQL.
- Frontend: **production build succeeded; 2 unit tests passed**.
- Local smoke: API health, SPA serving, all four roles, manager leave approval, office-role guard,
  employee check-in/out, approved WFH check-in, and role-specific admin pages.

Remaining tasks require access or devices not available in this workspace:

1. **Finish Render staging:** correct `DATABASE_URL` to the full internal Postgres URL for a
   web service in the same Render account and region. To provision public demo accounts, deploy
   this code with `DEMO_MODE=true` and a `DEMO_PASSWORD` of at least 12 characters against a
   fresh, disposable, fictional-data database. The current blueprint is intentionally free/demo-tier:
   Render free web services sleep and free Postgres expires after 30 days. Do not use it for real
   HR data; switch to paid always-on plans before production. Docker was unavailable locally, so the
   container build was not run.
2. **Phone GPS and PWA testing:** after the user deploys the app to HTTPS, test it on their Android
   or iPhone using `docs/MANUAL_TEST_CHECKLIST.md` (inside/outside fence, boundary, denied permission,
   GPS-off, offline and refresh). Do not treat simulated desktop coordinates as a phone test.
3. **Go-live data:** Super-admin must enter verified Venxr office coordinates and HR must import
   verified employee data. Do not use the example demo organization for go-live.

---

## 5. Known issues / limitations / gotchas

- Frontend production build and focused tests pass; major local role and attendance flows were
  smoke-tested. Real-device/browser variations still need testing.
- Already fixed in `AttendanceCard`: inline `onChange` prop caused an infinite reload loop; now stored in a ref. Keep that pattern for similar callback props.
- Real-device GPS never tested. Accuracy cap 150 m / radius strictness may need tuning at the actual office (settings page).
- Mock/fake GPS detection not implemented (browser can't detect it reliably) — document.
- No auto check-out; missed check-outs are handled via MISSED_CHECKOUT + regularisation (by design, no fabricated times).
- In-memory login rate limiter (single instance only). JWT in localStorage (XSS trade-off; React escapes output; no `dangerouslySetInnerHTML`).
- Leave can't span years; leave type quota changes don't retro-update existing balances; no carry-forward/encashment; no multi-level approval.
- Files in DB: fine for this scale; would move to object storage later.
- No email/push notifications (in-app only).
- Logo is a placeholder (`public/icons/*`, `Logo.jsx`, `favicon.svg`) — swap for official Venxr files from the mentor (rerun or replace PNGs).
- Holidays from WFH picker use device weekends (Sat/Sun); server validates the real configured weekend.
- An embedded PostgreSQL instance may have been used for tests; check its owning process before
  stopping it rather than assuming it is still running.

---

## 6. How to run things

```bash
# Backend (Windows, Git Bash)
cd backend
py -3.12 -m venv .venv            # already exists
.venv/Scripts/pip install -r requirements-dev.txt
.venv/Scripts/python -m pytest    # 97 tests, ~10 s on SQLite
TEST_DATABASE_URL=postgresql://user:pass@host:5432/db .venv/Scripts/python -m pytest   # against Postgres (drops schema public!)
.venv/Scripts/alembic upgrade head          # uses DATABASE_URL or sqlite:///./venxr_dev.db
.venv/Scripts/python -m scripts.seed_demo   # local demo data; production requires DEMO_MODE and DEMO_PASSWORD
.venv/Scripts/uvicorn app.main:app --reload --port 8000   # API docs at /api/docs

# Frontend
cd frontend
npm install
npm run dev      # http://localhost:5173, proxies /api to :8000
npm run build    # outputs to ../backend/static (then the backend serves the whole app)
```

Testing on a real phone requires HTTPS (geolocation is blocked on plain-http LAN IPs) — use the deployed URL or a tunnel (e.g. cloudflared/ngrok) to the backend serving the built app.

---

## 7. Ground rules carried over from the user's brief

- GPS attendance is the top priority; M0–M3 must genuinely work before polishing others.
- Roles enforced on the server; never trust role/IDs from the client.
- Don't fabricate test results, deployment success, real employees or office locations.
- Keep code readable and explainable (the intern must explain every line); avoid over-engineering.
- Follow Appendix A theme: navy `#050545`, arctic `#F8F9FD`, sky `#83C2F8` (never as text on white), graphite `#1A1A1A`, lavender `#DFE6FF`/periwinkle `#B7D2FF`, emerald `#04CA95`, coral `#FF7D85`, amber `#FEC530`, lilac `#B8A9FE`; Plus Jakarta Sans headings, Poppins body; spacing 8/16/24/32/40/56/72; pill buttons; thin outlined icons, no emoji; contrast ≥4.5:1 (status colours used as chip tints with dark text).

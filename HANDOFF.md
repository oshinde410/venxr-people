# Venxr People — Handoff Notes

Status snapshot for whoever (human or AI agent) continues this work.
The source of truth for requirements is the assignment PDF `Venxr_Internship_Assignment_HR_App_v1_3.pdf` (Build Venxr People: M0–M9, four roles, Friday go-live, Appendix A design theme).

**Priority order (from the brief):** M0 auth/roles → **M1 GPS attendance (highest)** → M2 leave → M3 WFH → M4–M9. A small app that works beats a large one that doesn't.

---

## 1. Where things stand

| Area | State |
|---|---|
| Backend (FastAPI), all modules M0–M9 | **Done, committed, 97 tests passing** on SQLite *and* real PostgreSQL |
| Alembic migration | **Done**; upgrade/downgrade/`alembic check` verified on PostgreSQL and SQLite |
| Setup scripts (bootstrap, CSV import, demo seed) | **Done**, smoke-tested |
| Frontend (React/Vite PWA) | **~80% written, NOT committed, NEVER built or run yet** |
| Docs (README, architecture, API, guides) | **Not started** |
| Deployment | **Not started** (nothing deployed; no hosting accounts used) |
| Real-phone GPS testing | **Not done** — do not claim it works on phones until tested |

Git: repo was created inside `venxr/` (the parent `C:\` is also a git repo — never commit there). Branch `main`, 3 commits. `frontend/` is entirely untracked.

```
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
scripts/seed_demo.py     LOCAL ONLY demo data (example.com users, password Demo@12345); --lat --lng --radius for your desk
tests/                   conftest (frozen clock, org fixture), test_geofence, test_auth, test_attendance,
                         test_leave_wfh, test_modules, test_migrations
requirements.txt / requirements-dev.txt / pytest.ini / .env.example
```
~103 API paths; see `http://localhost:8000/api/docs` when running.

CSV import columns: `email,full_name,designation,department,manager_email,role,joining_date,phone` (all-or-nothing transaction, two-pass so managers can appear after reports).

### Frontend (`frontend/`) — written, UNCOMMITTED, UNBUILT
```
package.json             react 19, react-router-dom 7, axios, lucide-react 1.x, pdfjs-dist 6, @fontsource fonts;
                         dev: vite 8, vite-plugin-pwa 2, vitest, testing-library, jsdom  (node_modules installed)
vite.config.js           /api proxy -> 127.0.0.1:8000, PWA manifest, build outDir ../backend/static, vitest config
index.html, public/      favicon.svg, robots.txt, icons/* (placeholder logo, generated by scripts/make_icons.py)
src/styles/              tokens.css (Appendix A colours/spacing), base.css, components.css, layout.css, attendance.css
src/api/client.js        axios instance, token store, 401/PASSWORD_CHANGE handlers, errorMessage(), downloadFile(), fetchObjectUrl()
src/auth/AuthContext.jsx useAuth(): user, login, logout, acceptToken, isAdmin/isSuperAdmin/isManager
src/hooks/useGeolocation.js  one-shot high-accuracy watch (≤12 s, stops at ≤25 m), error codes + explanations
src/hooks/useApi.js      useApi(url,{params,enabled}), useNow(), useOnline()
src/utils/format.js      formatMinutes (HH:MM), dates, money, status tones
src/components/          ui.jsx (Button, Card, Chip, StatusChip, Alert, Modal, Tabs, Segmented, Loadable, Field, PageHead, Stat),
                         Toast.jsx, Avatar.jsx (auth-fetched photos), icons.js (badge icon map), Logo.jsx,
                         Layout.jsx (topbar, sidebar ≥960px, bottom nav on phones; navItems() role-filtered),
                         AttendanceCard.jsx (consent modal, check-in/out, live counter synced to server time),
                         PdfViewer.jsx (pdf.js canvas renderer, lazy-loaded)
src/pages/               Login, ChangePassword, Home, Attendance, Leave, Wfh, Approvals, Team, People, Profile,
                         Notifications, More, Badges, Expenses, Policies (exports PolicyList & PolicyDetail), Goals, Appraisals
src/pages/admin/         EMPTY — see pending tasks
```

---

## 4. Pending tasks (in priority order)

1. **Finish frontend wiring (blocking — app can't run yet):**
   - `src/main.jsx` — import fonts (`@fontsource/plus-jakarta-sans/500.css`, `/700.css`, `@fontsource/poppins/400.css`, `/500.css`, `/600.css`, `/700.css`), the 5 CSS files in `src/styles/`, wrap in `BrowserRouter` + `AuthProvider` + `ToastProvider`.
   - `src/App.jsx` — routes: if `loading` → spinner; no user → `<Login/>`; `user.must_change_password` → `<ChangePassword/>`; else `<Layout/>` with routes: `/`, `/attendance`, `/leave`, `/wfh`, `/approvals`, `/team`, `/people`, `/people/:id`, `/badges`, `/expenses`, `/policies`, `/policies/:id`, `/goals`, `/appraisals`, `/notifications`, `/more`, `/admin/employees`, `/admin/leave`, `/admin/settings`; guard manager/admin routes client-side (server enforces anyway).
   - `src/test-setup.js` — `import '@testing-library/jest-dom/vitest'` (referenced by vite.config.js).
2. **Write admin pages** in `src/pages/admin/`:
   - `Employees.jsx`: list (`GET /employees?include_inactive=true`), add (`POST /employees` → show temp password once), edit (`PUT /employees/{id}`: role, designation, department, manager, joining date, active), reset password (`POST /employees/{id}/reset-password`), CSV import (`POST /employees/import`, template `GET /employees/import/template`; show per-row results and let admin download temp passwords as CSV), departments (`/departments` CRUD).
   - `LeaveSetup.jsx`: leave types (`GET/POST/PUT /leave/types`), per-employee balance (`GET /leave/balances/{user_id}`, `PUT /leave/balances/{user_id}/{type_id}` body `{allocated}`).
   - `Settings.jsx`: Super-admin: company settings (`GET/PUT /settings`: company_name, timezone, max_gps_accuracy_m, weekend_days "6,7"), offices (`GET/POST/PUT /offices`, with a **"Use my current location"** button using `useGeolocation` to fill lat/lng, radius 20–5000 m, active toggle, link to Google Maps for checking). Admin: holidays (`GET/POST/DELETE /holidays`), audit log (`GET /audit-logs`). HR (non-super) sees holidays + audit only.
3. **Build & fix:** `cd frontend && npm run build` — expect some errors. Known/suspected:
   - `Layout.jsx` imports `UserCog` from lucide-react — not verified to exist in v1.x (others were verified). Replace if missing.
   - `Policies.jsx` has a junk `<CheckCircle2 ... style={{display:'none'}} />` inside the "You have confirmed…" Alert — remove it.
   - pdfjs worker import `pdfjs-dist/build/pdf.worker.min.mjs?url` (file exists) — check it bundles under Vite 8.
   - `vite-plugin-pwa` 2.0 + Vite 8 compatibility unverified.
4. **Run end-to-end locally:** `cd backend && .venv/Scripts/python -m scripts.seed_demo --lat <yourLat> --lng <yourLng>` then `.venv/Scripts/uvicorn app.main:app --reload`, and `cd frontend && npm run dev` (http://localhost:5173; localhost counts as secure context so geolocation works). Click through every role (demo logins printed by the seed). Verify check-in inside/outside, WFH flow, leave approve, live counter after refresh.
5. **Commit** frontend in logical commits (ends with the `Co-Authored-By` line used in history).
6. **Docs** (required deliverables): `README.md` (setup, env, seed, run, test, deploy), `docs/ARCHITECTURE.md` (one page: stack & why, data model, roles, GPS handling, known limits), `docs/API.md` (or point to `/api/docs` + list), `docs/DEPLOYMENT.md`, `docs/MOBILE_INSTALL.md` (Android Chrome "Install app", iOS Safari Share → Add to Home Screen; iOS needs 16.4+ for good PWA behaviour), `docs/GETTING_STARTED.md` (one-page employee guide), `docs/MANUAL_TEST_CHECKLIST.md` (incl. real-phone GPS tests: inside, outside, boundary, denied permission, GPS off, airplane mode, refresh during session, WFH), `docs/KNOWN_LIMITATIONS.md`.
7. **Deployment config:** e.g. `render.yaml` / `Dockerfile` — build frontend → `backend/static`, `pip install -r requirements.txt`, `alembic upgrade head`, `uvicorn app.main:app --host 0.0.0.0 --port $PORT`; managed PostgreSQL; env `ENVIRONMENT=production`, `JWT_SECRET`, `DATABASE_URL`, `ALLOWED_EMAIL_DOMAIN`, `CORS_ORIGINS=` (empty for same origin). Note free-tier sleep/cold-start risk on Friday — consider a paid instance or keep-alive. Then `python -m scripts.bootstrap` on the server. **Do not claim deployment succeeded unless it actually did.**
8. **Go-live data:** real office coordinates set by Super-admin in the app (don't hardcode), real employees via CSV — **never fabricate real Venxr people/locations/reporting lines.**
9. Optional: frontend unit tests (vitest) for `formatMinutes`, geolocation error mapping, AttendanceCard counter; CI.

---

## 5. Known issues / limitations / gotchas

- Frontend never compiled — treat all frontend code as unverified.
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
- An embedded PostgreSQL (pgserver) may still be running from testing, data dir in the Claude scratchpad (`...\Temp\claude\s\495657524326\scratchpad\pgdata`, port 7631). It's only for testing; safe to stop/ignore.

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
.venv/Scripts/python -m scripts.seed_demo   # local demo data (refuses in production)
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

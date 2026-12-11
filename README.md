# Venxr People

Venxr People is a multi-organization HR PWA built with FastAPI, SQLAlchemy, React and Vite.
Each organization has isolated company data and its own administrators.

## Quick start

Prerequisites: Python 3.12 and Node.js 20+.

```powershell
cd backend
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m scripts.seed_demo
.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

In another terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Demo accounts are listed by `scripts/seed_demo.py`; all use `Demo@12345`.
Production demo seeding requires `DEMO_MODE=true` and a `DEMO_PASSWORD` of at least 12 characters.

## Verification

```powershell
cd backend
.venv\Scripts\python -m pytest

cd ..\frontend
npm run build
npm test
```

The production frontend build is written to `backend/static/`. FastAPI serves the API and the
built PWA from the same origin.

## Organization onboarding

- A new organization registers from the sign-in screen; its creator becomes its first Super-admin.
- New accounts for the default Venxr organization must use `@venxr.tech`. Existing demo accounts
  such as `admin@example.com` remain unchanged and can still sign in. Other organizations use their
  configured work email domain.
- HR admins and Super-admins review requests under **Employees → Registration requests**.
- Google sign-in is optional. Configure a Google Identity Services Web client ID as
  `GOOGLE_CLIENT_ID` and add the deployed app origin to its authorized JavaScript origins.
- Super-admins can update their organization's work email domain under **Offices & settings**;
  Venxr's `@venxr.tech` domain is fixed.

## Environment

Copy `backend/.env.example` to `backend/.env` and set `JWT_SECRET` and `DATABASE_URL`.
`ALLOWED_EMAIL_DOMAIN` is retained for the historical Venxr migration; the current Venxr domain is
fixed to `venxr.tech`. Other organization domains are managed in the app. Set `GOOGLE_CLIENT_ID` to
enable Google sign-in. Configure the `SMTP_*`
variables in `backend/.env.example` with a verified sender to deliver employee credentials and
birthday/work-anniversary reminders. Same-origin deployment should leave `CORS_ORIGINS` empty.
PostgreSQL is recommended for production. Employees can opt in to automatic geofence attendance.
GPS is sampled only while the app is open and visible; automatic check-out occurs after two
continuous minutes outside an office boundary. The app cannot monitor location while closed.

More detail:

- [Project structure and implementation guide](docs/PROJECT_GUIDE.md)
- [Architecture](docs/ARCHITECTURE.md)
- [API](docs/API.md)
- [Deployment](docs/DEPLOYMENT.md)
- [Mobile installation](docs/MOBILE_INSTALL.md)
- [Getting started](docs/GETTING_STARTED.md)
- [Manual test checklist](docs/MANUAL_TEST_CHECKLIST.md)
- [Known limitations](docs/KNOWN_LIMITATIONS.md)

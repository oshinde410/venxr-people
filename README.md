# Venxr People

Venxr People is a single-origin HR PWA built with FastAPI, SQLAlchemy, React and Vite.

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

## Environment

Copy `backend/.env.example` to `backend/.env` and set at least `JWT_SECRET`,
`DATABASE_URL`, `ALLOWED_EMAIL_DOMAIN` and `CORS_ORIGINS`. Same-origin deployment should leave
`CORS_ORIGINS` empty. PostgreSQL is recommended for production.

More detail:

- [Project structure and implementation guide](docs/PROJECT_GUIDE.md)
- [Architecture](docs/ARCHITECTURE.md)
- [API](docs/API.md)
- [Deployment](docs/DEPLOYMENT.md)
- [Mobile installation](docs/MOBILE_INSTALL.md)
- [Getting started](docs/GETTING_STARTED.md)
- [Manual test checklist](docs/MANUAL_TEST_CHECKLIST.md)
- [Known limitations](docs/KNOWN_LIMITATIONS.md)

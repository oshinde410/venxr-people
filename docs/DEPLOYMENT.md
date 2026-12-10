# Deployment

The included `Dockerfile` builds the React PWA, copies the output into `backend/static`, installs
Python dependencies, applies Alembic migrations at startup and starts Uvicorn. `render.yaml` is a
cost-conscious **staging/demo blueprint** for Render. Its free web service can sleep, and its free
PostgreSQL database expires after 30 days. It is not suitable for company go-live.

## Render staging setup

1. Push this repository to a private GitHub repository in your own account or organization.
2. In Render, choose **New → Blueprint**, connect that repository, and select `render.yaml`.
3. Review the resources and costs before applying. Enter `ALLOWED_EMAIL_DOMAIN` when prompted.
   The blueprint sets `JWT_SECRET` to a generated secret and links `DATABASE_URL` to its Postgres
   service; never put secrets in `render.yaml` or source control.
4. Wait for the service deploy to complete and check `https://<service>.onrender.com/api/health`.
5. Bootstrap the initial Super-admin. Free web instances do not provide shell access, so run this
   once from a trusted local terminal. Copy the database's **external** connection string into
   `DATABASE_URL` locally; do not send it in chat or commit it:

   ```powershell
   Set-Location backend
   py -3.12 -m venv .venv
   .\.venv\Scripts\python -m pip install -r requirements.txt
   $env:DATABASE_URL = "postgresql+psycopg://USER:PASSWORD@HOST:PORT/DATABASE?sslmode=require"
   .\.venv\Scripts\python -m scripts.bootstrap --email admin@company.com --name "Super Admin"
   Remove-Item Env:DATABASE_URL
   ```

6. Sign in, change the temporary password, set the verified office geofence and import real
   employee data. Then perform the phone tests in `MANUAL_TEST_CHECKLIST.md`.

For production, choose paid, always-on web and database plans before launch. The free PostgreSQL
database has a 30-day lifetime and no backups; do not put real HR data in it. Confirm the selected
plans and billing in Render before changing the blueprint.

Before deployment, set:

- `ENVIRONMENT=production`
- `JWT_SECRET` with at least 32 random characters
- `DATABASE_URL`
- `ALLOWED_EMAIL_DOMAIN`
- `CORS_ORIGINS=` for same-origin hosting

Deploy with HTTPS. The browser geolocation API is unavailable over insecure HTTP. Paid Render
services provide shell access, so on a paid plan you can also run the bootstrap command from the
service shell. Use the app to enter the real office coordinates and radius. Do not copy demo office
locations. Check the current Render plan limits and billing before go-live:
[Render free-instance limits](https://render.com/docs/free).

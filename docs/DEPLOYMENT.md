# Deployment

The included `Dockerfile` builds the React PWA, copies the output into `backend/static`, installs
Python dependencies, applies Alembic migrations at startup and starts Uvicorn. `render.yaml` is a
cost-conscious **staging/demo blueprint** for Render. Its free web service can sleep, and its free
PostgreSQL database expires after 30 days. It is not suitable for company go-live.

## Render staging setup

1. Push this repository to a private GitHub repository in your own account or organization.
2. In Render, choose **New → Blueprint**, connect that repository, and select `render.yaml`.
3. Review the resources and costs before applying. `ALLOWED_EMAIL_DOMAIN` is optional and is only
   read by the historical Venxr migration; the current Venxr tenant is fixed to `venxr.tech`.
   New organizations set their own email domain in the app.
   The blueprint sets `JWT_SECRET` to a generated secret and links `DATABASE_URL` to its Postgres
   service; never put secrets in `render.yaml` or source control.
4. To enable Google sign-in, set `GOOGLE_CLIENT_ID` in the service environment (the Render
   blueprint marks it as a value to provide) and add the exact HTTPS application origin to the
   Google Identity Services Web client's authorized JavaScript origins. The login page displays
   Google sign-in only when this server-side setting is present. Leave it unset to disable Google
   sign-in.
5. Wait for the service deploy to complete and check `https://<service>.onrender.com/api/health`.
6. To use the fictional demo accounts instead of creating a real Super-admin, follow the
   **Demo-only logins** section below. Otherwise, bootstrap the initial Super-admin. Free web
   instances do not provide shell access, so run this once from a trusted local terminal. Copy the
   database's **external** connection string into `DATABASE_URL` locally; do not send it in chat or
   commit it:

   ```powershell
   Set-Location backend
   py -3.12 -m venv .venv
   .\.venv\Scripts\python -m pip install -r requirements.txt
   $env:DATABASE_URL = "postgresql+psycopg://USER:PASSWORD@HOST:PORT/DATABASE?sslmode=require"
   .\.venv\Scripts\python -m scripts.bootstrap --email admin@company.com --name "Super Admin"
   Remove-Item Env:DATABASE_URL
   ```

7. Sign in, change the temporary password, set the verified office geofence and import real
   employee data. HR or Super-admin can register each office Wi-Fi SSID/BSSID and set its
   minimum RSSI in the app. For a new organization, register it from the sign-in page; the creator becomes
   its first Super-admin. Set the work email domain in **Offices & settings**. New users can then
   request accounts with that domain, and company HR/Super-admins approve those requests in
   **Employees → Registration requests**. Then perform the phone tests in `MANUAL_TEST_CHECKLIST.md`.

## Email delivery and scheduled location checks

Configure these environment variables on the backend deployment to deliver employee welcome
messages, birthday reminders and work-anniversary reminders:

- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`
- `SMTP_FROM_EMAIL` and `SMTP_FROM_NAME` (the sender address must be verified with the provider)
- `SMTP_STARTTLS=true` for typical port 587 providers; use `SMTP_SSL=true` and
  `SMTP_STARTTLS=false` for implicit TLS providers such as port 465

Keep SMTP credentials in the hosting provider's secret environment, never in source control or chat.
Each tenant's HR address is used as Reply-To for employee messages; messages to HR use a
Super-admin address as Reply-To. If delivery is not configured or fails, employee creation still
succeeds but the UI reports that the welcome email was not sent and presents the temporary password
to the admin. CSV imports report delivery errors per created row.

The app checks milestone dates in each organization's configured timezone and starts sending from
09:00 local time. The database ledger prevents routine duplicate sends and retries delivery up to
five times. As with ordinary SMTP delivery, a process crash after a mail provider accepts a message
but before the ledger is marked sent can rarely result in a duplicate; use a provider with delivery
idempotency if strict exactly-once mail is required.

HR admins and Super-admins set the 1–8 hour scheduled and 2–30 minute presence-check intervals
under **Holidays & audit** or **Offices & settings**. Employees must separately opt in. The PWA
samples only while visible. The Android app uses an ongoing-notification foreground service for
consented Wi-Fi samples while closed; it stops at check-out and can still be stopped by Android or
the user. Browser suspension, permission denial, inaccurate GPS, and spoofed Wi-Fi observations
mean samples cannot prove continuous presence. No periodic coordinates or raw Wi-Fi observations
are retained.

## Demo-only logins

Use this only with a fresh, disposable database containing fictional data. Never enable it on a
database with real employee records. The demo seed includes a placeholder office location and
sample attendance, leave, expenses, and policies.

In the Render web service's environment settings, set:

- `DEMO_MODE=true`
- `DEMO_PASSWORD` to a password of at least 12 characters

Save and redeploy. On startup, the container applies migrations and seeds demo records only when
the database has no users. It skips seeding when all demo accounts already exist, making restarts
safe; it refuses to seed a partially populated or otherwise non-empty database. The password is
read from the service environment and is not printed to production logs. Keep `DEMO_MODE` unset or
`false` on every non-demo deployment.

All demo accounts share the password set in `DEMO_PASSWORD`:

| Role | Login |
| --- | --- |
| Super-admin | `admin@example.com` |
| HR admin | `hr@example.com` |
| Managers | `bh@example.com`, `eng.head@example.com`, `eng.lead@example.com`, `sales.head@example.com` |
| Employees | `dev1@example.com`, `dev2@example.com`, `sales1@example.com`, `sales2@example.com` |


These are shared public demo credentials with full role permissions. The accounts and all seeded
data are fictional. To switch to real HR data, use a separate clean deployment/database and keep
demo mode disabled.

For production, choose paid, always-on web and database plans before launch. The free PostgreSQL
database has a 30-day lifetime and no backups; do not put real HR data in it. Confirm the selected
plans and billing in Render before changing the blueprint.

Before deployment, set:

- `ENVIRONMENT=production`
- `JWT_SECRET` with at least 32 random characters
- `DATABASE_URL`
- `GOOGLE_CLIENT_ID` (optional; required only for Google sign-in)
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`,
  `SMTP_FROM_NAME`, `SMTP_STARTTLS`, `SMTP_SSL` (optional; required for mail delivery)
- `CORS_ORIGINS=` for same-origin hosting (the Capacitor `https://localhost` origin is allowed
  automatically for the Android app)

Deploy with HTTPS. The browser geolocation API is unavailable over insecure HTTP. Paid Render
services provide shell access, so on a paid plan you can also run the bootstrap command from the
service shell. Use the app to enter the real office coordinates and radius. Do not copy demo office
locations. Check the current Render plan limits and billing before go-live:
[Render free-instance limits](https://render.com/docs/free).

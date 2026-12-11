# API

The interactive, generated API reference is available at `/api/docs` and `/api/openapi.json`.

Major route groups:

- `/api/auth/*`: login, user/company registration, Google sign-in, approval queue, current user,
  password change, logout, attendance location consent and separate automatic/periodic monitoring consent
- `/api/employees/*`: directory, employee administration and CSV import
- `/api/departments`, `/api/org/*`: departments and reporting hierarchy
- `/api/offices`, `/api/settings`, `/api/holidays`, `/api/audit-logs`: company configuration
- `/api/offices/geofences`: active office coordinates and circle or four-corner boundaries for authenticated map previews
- `/api/attendance/*`: check-in/out, automatic and periodic foreground location samples, history, team view,
  export, employee regularisation and HR/Super-admin manual attendance entries
- `/api/branding*`: public company-branded sign-in assets and HR/Super-admin branding management
- `/api/leave/*`: types, balances, requests, decisions and calendar
- `/api/wfh/*`: WFH requests and decisions
- `/api/badges/*`, `/api/expenses/*`, `/api/policies/*`, `/api/goals/*`, `/api/appraisals/*`

Organization onboarding:

- `POST /api/auth/register-company` creates an organization and signs in its first Super-admin.
- `POST /api/auth/register` creates a pending account for an email domain configured by an
  organization. The default Venxr organization accepts new accounts only from `@venxr.tech`;
  existing demo accounts (for example, `admin@example.com`) can still sign in. HR admins and
  Super-admins can review requests through
  `GET /api/auth/registrations/pending` and the registration `approve`/`reject` endpoints.
- `GET /api/auth/google/config` reports whether Google sign-in is configured; `POST /api/auth/google`
  verifies a Google Identity Services credential. Set `GOOGLE_CLIENT_ID` to enable it. New Google
  users still require company approval.

Authenticated API access tokens contain the owning organization ID. Company data queries and writes
are scoped to that tenant; the initial migration preserves existing rows under the Venxr organization.

The server is the authority for all authorization and GPS decisions. API errors use a string or
an object such as `{"detail":{"code":"OUTSIDE_GEOFENCE","message":"..."}}`.

HR admins and Super-admins can set the tenant's scheduled location-check interval through
`PUT /api/settings/location-monitoring` (1–8 hours). The authenticated employee app polls
`GET /api/attendance/location-monitor/status` and submits a due sample to
`POST /api/attendance/location-monitor/check`. The server accepts checks only during an active
office session and after separate monitoring consent. It stores a timestamp and inside/outside/
unknown result, not the periodic coordinates. Three consecutive valid outside results create
in-app notifications for that tenant's HR admins. A PWA cannot reliably obtain location while
closed or hidden; this is foreground-only sampling, not continuous attendance proof.

Employees can opt in through `POST /api/auth/auto-attendance-consent` and withdraw through
`DELETE /api/auth/auto-attendance-consent`. The visible app submits a GPS sample to
`POST /api/attendance/auto-attendance/sample` about once a minute. A valid inside sample checks in
automatically; two continuous minutes of valid outside samples check out. Unknown or delayed
samples reset the exit timer. Sample responses include `checkout_in_seconds`, which the app uses
to display the remaining checkout countdown; a valid sample at or after zero confirms checkout.
This is foreground-only and requires location consent; intermediate sample coordinates are not
stored. A manual checkout suppresses automatic re-entry until the app observes the device outside
the office boundary.

`GET /api/attendance/me/today` includes `location_points` for the authenticated employee's current
day office check-ins and check-outs. These coordinates are not included in manager, team, history
or export responses. The attendance map uses OpenStreetMap tiles, whose requested areas can reveal
approximate locations to the tile provider.

HR admins and Super-admins can create a completed entry for a past attendance date through
`POST /api/attendance/admin/manual-entries`. The endpoint accepts a tenant-local work date and
check-in/check-out times, mode, employee ID, and reason; it rejects future, overlong, or overlapping
sessions. Entries appear in the employee's normal history, are marked `closed_by: "ADMIN"`, notify
the employee, and record the acting administrator and reason in the audit log.

Company logo and login background are managed under `/api/settings/branding` by HR admins and
Super-admins. Uploads accept JPEG, PNG, or WebP images up to 2 MB. `GET /api/branding?email_domain=...`
returns only the public branding associated with that active organization email domain; its image
URLs serve only the configured assets. Unconfigured images use the default Venxr appearance.

Employee create/import operations generate temporary passwords and attempt to send a welcome email.
Birthday and work-anniversary reminders are queued and sent on the organization's local date, from
09:00 onward. Configure SMTP through deployment environment variables; a verified shared sender is
used and the relevant company HR address is set as Reply-To (a Super-admin is used for HR recipients).

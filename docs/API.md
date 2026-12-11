# API

The interactive, generated API reference is available at `/api/docs` and `/api/openapi.json`.

Major route groups:

- `/api/auth/*`: login, user/company registration, Google sign-in, approval queue, current user,
  password change, logout, attendance location consent and separate periodic-monitoring consent
- `/api/employees/*`: directory, employee administration and CSV import
- `/api/departments`, `/api/org/*`: departments and reporting hierarchy
- `/api/offices`, `/api/settings`, `/api/holidays`, `/api/audit-logs`: company configuration
- `/api/offices/geofences`: active office coordinates and radii for authenticated map previews
- `/api/attendance/*`: check-in/out, foreground location-monitor status/samples, history, team view,
  export and regularisation
- `/api/leave/*`: types, balances, requests, decisions and calendar
- `/api/wfh/*`: WFH requests and decisions
- `/api/badges/*`, `/api/expenses/*`, `/api/policies/*`, `/api/goals/*`, `/api/appraisals/*`

Organization onboarding:

- `POST /api/auth/register-company` creates an organization and signs in its first Super-admin.
- `POST /api/auth/register` creates a pending account for an email domain configured by an
  organization. HR admins and Super-admins can review it through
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

`GET /api/attendance/me/today` includes `location_points` for the authenticated employee's current
day office check-ins and check-outs. These coordinates are not included in manager, team, history
or export responses. The attendance map uses OpenStreetMap tiles, whose requested areas can reveal
approximate locations to the tile provider.

Employee create/import operations generate temporary passwords and attempt to send a welcome email.
Birthday and work-anniversary reminders are queued and sent on the organization's local date, from
09:00 onward. Configure SMTP through deployment environment variables; a verified shared sender is
used and the relevant company HR address is set as Reply-To (a Super-admin is used for HR recipients).

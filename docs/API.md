# API

The interactive, generated API reference is available at `/api/docs` and `/api/openapi.json`.

Major route groups:

- `/api/auth/*`: login, current user, password change, logout and location consent
- `/api/employees/*`: directory, employee administration and CSV import
- `/api/departments`, `/api/org/*`: departments and reporting hierarchy
- `/api/offices`, `/api/settings`, `/api/holidays`, `/api/audit-logs`: company configuration
- `/api/offices/geofences`: active office coordinates and radii for authenticated map previews
- `/api/attendance/*`: check-in/out, history, team view, export and regularisation
- `/api/leave/*`: types, balances, requests, decisions and calendar
- `/api/wfh/*`: WFH requests and decisions
- `/api/badges/*`, `/api/expenses/*`, `/api/policies/*`, `/api/goals/*`, `/api/appraisals/*`

The server is the authority for all authorization and GPS decisions. API errors use a string or
an object such as `{"detail":{"code":"OUTSIDE_GEOFENCE","message":"..."}}`.

`GET /api/attendance/me/today` includes `location_points` for the authenticated employee's current
day office check-ins and check-outs. These coordinates are not included in manager, team, history
or export responses. The attendance map uses OpenStreetMap tiles, whose requested areas can reveal
approximate locations to the tile provider.

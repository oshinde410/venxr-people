# Architecture

Venxr People is a FastAPI and SQLAlchemy backend with a React 19/Vite PWA frontend. Both are
deployed from one origin: `/api/*` belongs to the API and the rest of the routes serve the SPA.
This avoids cross-origin cookies and gives browser geolocation a secure, consistent context.

PostgreSQL is the production database and SQLite is used for local development and tests. Alembic
owns schema changes. JWTs are bearer tokens; the server enforces role and hierarchy checks.

The data model covers users, departments, offices, holidays, attendance sessions, leave/WFH
requests, expenses, policies, badges, goals, appraisals, notifications and audit logs.
Receipts and policy PDFs are stored in the database with server-side access checks.

GPS check-in is calculated by the server using Haversine distance. A request succeeds only inside
an active office radius and within the configured GPS accuracy limit. WFH unlocks check-in only
for an approved request covering the current work date. Authenticated users can retrieve active
office geofences for map previews. The signed-in employee's current-day office check-in/out points
are included only in their own today response; team, manager, history and export views do not return
those coordinates.

Map previews use OpenStreetMap tiles with attribution; tile requests reveal the displayed map area
to OpenStreetMap. The attendance card always shows office geofences and, after a successful office
punch, the employee's own check-in/out points. OpenStreetMap can infer the approximate locations
shown from the tile areas requested, but receives no GPS coordinates directly.

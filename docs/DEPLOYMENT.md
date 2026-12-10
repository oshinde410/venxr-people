# Deployment

The included `Dockerfile` builds the React PWA, copies the output into `backend/static`, installs
Python dependencies and starts Uvicorn. `render.yaml` provides a Render Web Service and PostgreSQL
example.

Before deployment, set:

- `ENVIRONMENT=production`
- `JWT_SECRET` with at least 32 random characters
- `DATABASE_URL`
- `ALLOWED_EMAIL_DOMAIN`
- `CORS_ORIGINS=` for same-origin hosting

Deploy with HTTPS. The browser geolocation API is unavailable over insecure HTTP.
After migrations, create the first account by running this in the deployed environment:

```text
python -m scripts.bootstrap --email name@company.com --name "Super Admin"
```

Use the app to enter the real office coordinates and radius. Do not copy demo office locations.
Free hosting tiers may sleep; use a paid always-on instance or keep-alive service for Friday.

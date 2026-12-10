FROM node:20 AS frontend
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
WORKDIR /app
ENV PYTHONUNBUFFERED=1
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./backend/
COPY --from=frontend /app/backend/static ./backend/static
WORKDIR /app/backend
EXPOSE 10000
CMD ["sh", "-c", "python -m alembic upgrade head && if [ \"${DEMO_MODE:-false}\" = \"true\" ]; then python -m scripts.seed_demo; fi && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-10000}"]

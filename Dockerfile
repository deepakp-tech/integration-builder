# Stage 1: build the React/Vite frontend
FROM node:24-slim AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: Python 3.12 runtime serving both FastAPI and built frontend
FROM python:3.12-slim AS runtime
WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY pyproject.toml ./
COPY app ./app
COPY builder ./builder
COPY ce_runtime ./ce_runtime
COPY configs ./configs
COPY harness ./harness
COPY model ./model
COPY schema.py ./
COPY scripts ./scripts
COPY tests/fixtures/calendly_profile.json ./tests/fixtures/calendly_profile.json

RUN pip install --no-cache-dir -e . \
    && mkdir -p /app/data

COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

EXPOSE 8000
CMD ["sh", "-c", "uvicorn --factory app.api:app_factory --host 0.0.0.0 --port ${PORT:-8000}"]

# ==============================================================================
# Unified Production Multi-Stage Dockerfile for SmartPrinter (Railway / Cloud)
# Stage 1: Builds the React + TypeScript + Tailwind SPA bundle
# Stage 2: Runs FastAPI + Alembic + WebSockets + SPA on a single HTTPS origin
# ==============================================================================

FROM node:22-alpine AS web-builder
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
ARG VITE_API_URL=""
ARG VITE_API_BASE_URL=""
ARG VITE_WS_BASE_URL=""
ENV VITE_API_URL=$VITE_API_URL
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
ENV VITE_WS_BASE_URL=$VITE_WS_BASE_URL
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    STATIC_WEB_DIR=/app/web_dist \
    LOCAL_STORAGE_DIR=/app/storage_data

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/alembic.ini ./alembic.ini
COPY backend/alembic ./alembic
COPY backend/app ./app
COPY --from=web-builder /web/dist /app/web_dist

RUN mkdir -p /app/storage_data

EXPOSE 8000

CMD ["sh", "-c", "mkdir -p /app/storage_data && alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*' --timeout-keep-alive 75"]

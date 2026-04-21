# Multi-stage: build the frontend, copy its dist into the backend image,
# FastAPI serves the static bundle from `/` and the API from `/api` + `/ws`.
#
# This gives you a single container / single port — ideal for ngrok self-host.

# ---- Stage 1: frontend bundle ----------------------------------------------
FROM node:22-alpine AS frontend
WORKDIR /app

COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install --no-audit --no-fund

COPY frontend/ ./
RUN npm run build

# ---- Stage 2: backend runtime -----------------------------------------------
FROM python:3.11-slim AS runtime
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl \
  && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY --from=frontend /app/dist ./static

ENV PYTHONUNBUFFERED=1
ENV TRANSLACHAT_STATIC_DIR=/app/static
EXPOSE 8400

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8400"]

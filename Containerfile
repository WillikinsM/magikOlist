# syntax=docker/dockerfile:1

# -------------------------------------------------------------
# Stage 1: Build Preact UI with Vite
# -------------------------------------------------------------
FROM node:22-alpine AS frontend-builder
WORKDIR /build/frontend

# Cache npm layers
COPY frontend/package.json ./
RUN npm install

# Build production assets
COPY frontend/ ./
RUN npm run build

# -------------------------------------------------------------
# Stage 2: Production Python Backend Runtime
# -------------------------------------------------------------
FROM python:3.15-slim AS runtime

# Security: Install minimal OS security updates and drop privileges
RUN apt-get update && apt-get upgrade -y && \
    apt-get install -y --no-install-recommends ca-certificates && \
    rm -rf /var/lib/apt/lists/*

# Create non-root user (UID 10001)
RUN groupadd -g 10001 appuser && \
    useradd -u 10001 -g appuser -s /bin/sh -m appuser

WORKDIR /app

# Install Python dependencies
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend code
COPY magikolist/ ./magikolist/
COPY pyproject.toml ./

# Copy compiled Preact UI from Stage 1 into backend static directory
COPY --from=frontend-builder /build/frontend/dist /app/magikolist/static

# Setup data directory with correct non-root permissions
RUN mkdir -p /app/data && chown -R appuser:appuser /app

USER appuser

ENV PYTHONUNBUFFERED=1 \
    MAGIKOLIST_DATA_DIR=/app/data \
    HOST=0.0.0.0 \
    PORT=8080

EXPOSE 8080

# Healthcheck probe
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/healthz')" || exit 1

CMD ["uvicorn", "magikolist.api.main:app", "--host", "0.0.0.0", "--port", "8080"]

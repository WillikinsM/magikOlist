"""Prometheus metrics registry, health monitoring & structured logging."""

import json
import logging
import time
from typing import Any
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from prometheus_client import (
    Counter,
    Histogram,
    Gauge,
    CollectorRegistry,
    generate_latest,
    CONTENT_TYPE_LATEST,
)

# Custom Prometheus Registry
registry = CollectorRegistry()

# HTTP Metrics
HTTP_REQUESTS_TOTAL = Counter(
    "magikolist_http_requests_total",
    "Total HTTP requests received",
    ["method", "endpoint", "status_code"],
    registry=registry,
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "magikolist_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "endpoint"],
    buckets=[0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0],
    registry=registry,
)

# Domain Metrics
SHUFFLES_TOTAL = Counter(
    "magikolist_shuffles_total",
    "Total shuffle operations performed",
    ["status", "mode"],  # status: success/error, mode: inplace/mirror
    registry=registry,
)

CAR_BLOCKS_CREATED_TOTAL = Counter(
    "magikolist_car_blocks_created_total",
    "Total car blocks generated",
    ["strategy"],  # strategy: disjoint/rolling
    registry=registry,
)

TRACKS_SYNCED_TOTAL = Counter(
    "magikolist_tracks_synced_total",
    "Total tracks synced from YouTube Music",
    registry=registry,
)

AI_CURATIONS_TOTAL = Counter(
    "magikolist_ai_curations_total",
    "Total AI playlist curations requested",
    ["status"],  # status: success/error
    registry=registry,
)

SYNC_DURATION_SECONDS = Histogram(
    "magikolist_sync_duration_seconds",
    "Time taken to ingest and sync YouTube Music playlist",
    buckets=[1.0, 2.5, 5.0, 10.0, 20.0, 45.0, 90.0, 180.0],
    registry=registry,
)

ACTIVE_CLOUD_USERS = Gauge(
    "magikolist_active_cloud_users",
    "Number of users with 24/7 cloud sync enabled",
    registry=registry,
)


class StructuredLogger:
    """JSON structured logging for Loki, container log aggregators, or systemd journal."""

    def __init__(self, name: str = "magikolist"):
        self.logger = logging.getLogger(name)
        if not self.logger.handlers:
            handler = logging.StreamHandler()
            handler.setFormatter(logging.Formatter("%(message)s"))
            self.logger.addHandler(handler)
            self.logger.setLevel(logging.INFO)

    def _format(self, level: str, message: str, extra: dict[str, Any] | None = None) -> str:
        record = {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "level": level.upper(),
            "message": message,
        }
        if extra:
            # Mask any accidental keys
            safe_extra = {
                k: ("****" if any(s in k.lower() for s in ["key", "token", "secret", "cookie"]) else v)
                for k, v in extra.items()
            }
            record.update(safe_extra)
        return json.dumps(record)

    def info(self, message: str, **kwargs):
        self.logger.info(self._format("info", message, kwargs))

    def warning(self, message: str, **kwargs):
        self.logger.warning(self._format("warning", message, kwargs))

    def error(self, message: str, **kwargs):
        self.logger.error(self._format("error", message, kwargs))


logger = StructuredLogger()


class MetricsMiddleware(BaseHTTPMiddleware):
    """Tracks HTTP request counts and durations for Prometheus."""

    async def dispatch(self, request: Request, call_next) -> Response:
        start_time = time.time()
        method = request.method
        path = request.url.path

        # Normalize path for prometheus labels to prevent cardinality explosion
        normalized_path = path
        if path.startswith("/api/playlists/") and len(path.split("/")) > 3:
            normalized_path = "/api/playlists/{id}"

        try:
            response = await call_next(request)
            status_code = str(response.status_code)
            return response
        except Exception:
            status_code = "500"
            raise
        finally:
            duration = time.time() - start_time
            if not path.startswith("/metrics"):
                HTTP_REQUESTS_TOTAL.labels(
                    method=method, endpoint=normalized_path, status_code=status_code
                ).inc()
                HTTP_REQUEST_DURATION_SECONDS.labels(
                    method=method, endpoint=normalized_path
                ).observe(duration)


def get_prometheus_metrics() -> Response:
    """Returns formatted Prometheus metrics payload."""
    data = generate_latest(registry)
    return Response(content=data, media_type=CONTENT_TYPE_LATEST)

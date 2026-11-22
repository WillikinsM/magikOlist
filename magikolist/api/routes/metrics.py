"""Monitoring & Health Probes API routes."""

from fastapi import APIRouter
from starlette.responses import JSONResponse, Response
from magikolist.core.monitoring import get_prometheus_metrics
from magikolist.db.database import db_manager

router = APIRouter(tags=["monitoring"])


@router.get("/metrics")
def metrics() -> Response:
    """Exports Prometheus metrics."""
    return get_prometheus_metrics()


@router.get("/healthz")
def liveness():
    """Liveness probe: verifies process is alive."""
    return JSONResponse(content={"status": "healthy"})


@router.get("/readyz")
def readiness():
    """Readiness probe: verifies database is accessible."""
    try:
        with db_manager.get_connection() as conn:
            conn.execute("SELECT 1")
        return JSONResponse(content={"status": "ready", "database": "connected"})
    except Exception as e:
        return JSONResponse(
            status_code=503,
            content={"status": "unhealthy", "database": str(e)},
        )

"""System routes: health, sources status."""
from __future__ import annotations

from fastapi import APIRouter, Request
from app.core.pipeline import run_analysis
from app.schemas import (
    HealthResponse, HealthEnvelope,
    SourcesStatusResponse, SourcesStatusEnvelope,
    Meta, SourceFreshness, IntegrationInfo,
    DataMode, FreshnessStatus, IntegrationSource,
)
from app.integration.registry import get_registry
from app.config import get_settings

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health", response_model=HealthEnvelope, response_model_exclude_none=False)
async def health_check(request: Request):
    """Health check endpoint - cheap, no upstream calls."""
    import time
    
    # Get app start time from state
    start_time = getattr(request.app.state, "start_time", time.time())
    uptime = time.time() - start_time
    
    settings = get_settings()
    
    data = HealthResponse(
        status="ok",
        version="1.0.0",
        data_mode_default=DataMode(settings.data_mode),
        uptime_seconds=round(uptime, 1),
    )
    
    meta = Meta(
        generated_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat().replace("+00:00", "Z"),
        data_mode=DataMode(settings.data_mode),
        sources={},
        integration=IntegrationInfo(
            fire_clustering=IntegrationSource.UNAVAILABLE,
            anomaly_detection=IntegrationSource.UNAVAILABLE,
            fires=IntegrationSource.UNAVAILABLE,
            air_quality=IntegrationSource.UNAVAILABLE,
            weather=IntegrationSource.UNAVAILABLE,
        ),
        warnings=[],
        disclaimer="Investigation-support only. Potential relationships are not proof of causation.",
    )
    
    return {"data": data, "meta": meta}


@router.get("/sources/status", response_model=SourcesStatusEnvelope, response_model_exclude_none=False)
def sources_status():
    """Get status of all data sources and integration functions."""
    registry = get_registry()
    registry.load()  # Ensure loaded
    
    # Run a quick analysis to get freshness (demo mode for speed)
    result = run_analysis(mode="demo", scenario="aligned")
    
    # Report the actual registry state so teammates can see what is wired up,
    # not just what the demo analysis used.
    def actual_source(key: str, expected: str) -> IntegrationSource:
        src = registry.get_source(key)
        if src == expected:
            return IntegrationSource(expected)
        if src == "unavailable":
            return IntegrationSource.FALLBACK
        return IntegrationSource(src)

    integration = IntegrationInfo(
        fire_clustering=actual_source("fire_clustering", "person2"),
        anomaly_detection=actual_source("anomaly_detection", "person2"),
        fires=actual_source("fires", "person1"),
        air_quality=actual_source("air_quality", "person1"),
        weather=actual_source("weather", "person1"),
    )
    result.meta.integration = integration
    
    return {"data": {"sources": result.meta.sources, "integration": integration}, "meta": result.meta}
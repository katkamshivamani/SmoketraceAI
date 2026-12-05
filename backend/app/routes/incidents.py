"""Incidents routes: incidents, map, summary, refresh."""
from __future__ import annotations

from fastapi import APIRouter, Query, HTTPException
from typing import Optional
from app.core.pipeline import run_analysis, build_map_response, build_summary_response
from app.schemas import (
    IncidentsResponse, IncidentsEnvelope,
    MapResponse, MapEnvelope,
    SummaryResponse, SummaryEnvelope,
    RefreshResponse, RefreshEnvelope,
    Incident, PriorityLevel,
    Meta, DataMode,
)
from app.core.cache import get_cache, cache_key
from app.config import get_settings, parse_bbox

router = APIRouter(prefix="/api", tags=["incidents"])


@router.get("/incidents", response_model=IncidentsEnvelope, response_model_exclude_none=False)
def get_incidents(
    bbox: Optional[str] = Query(None, description="west,south,east,north"),
    days: int = Query(1, ge=1, le=10),
    mode: str = Query("auto", pattern="^(auto|live|demo)$"),
    scenario: str = Query("aligned", pattern="^(aligned|opposite_wind|no_coverage)$"),
    refresh: bool = Query(False),
    min_priority: Optional[str] = Query(None, pattern="^(high|medium|low|minimal|insufficient_data)$"),
    limit: int = Query(50, ge=1, le=200),
):
    """Get fire-smoke incidents with priority scoring."""
    result = run_analysis(bbox=bbox, days=days, mode=mode, scenario=scenario, force_refresh=refresh)
    
    incidents = result.incidents
    
    # Filter by min_priority
    if min_priority:
        priority_order = {
            "high": 5, "medium": 4, "low": 3, "minimal": 2, "insufficient_data": 1
        }
        min_rank = priority_order[min_priority]
        incidents = [i for i in incidents if priority_order.get(i.priority.value, 0) >= min_rank]
    
    # Limit
    incidents = incidents[:limit]
    
    # Count by priority
    counts = {p: 0 for p in PriorityLevel}
    for inc in result.incidents:  # Count all, not just filtered
        counts[inc.priority] += 1
    
    data = IncidentsResponse(
        incidents=incidents,
        counts=counts,
    )
    
    return {"data": data, "meta": result.meta}


@router.get("/incidents/{incident_id}", response_model=IncidentsEnvelope, response_model_exclude_none=False)
def get_incident(
    incident_id: str,
    bbox: Optional[str] = Query(None, description="west,south,east,north"),
    days: int = Query(1, ge=1, le=10),
    mode: str = Query("auto", pattern="^(auto|live|demo)$"),
    scenario: str = Query("aligned", pattern="^(aligned|opposite_wind|no_coverage)$"),
    refresh: bool = Query(False),
):
    """Get single incident by ID."""
    result = run_analysis(bbox=bbox, days=days, mode=mode, scenario=scenario, force_refresh=refresh)
    
    incident = next((i for i in result.incidents if i.incident_id == incident_id), None)
    
    if incident is None:
        raise HTTPException(
            status_code=404,
            detail="Incident not found (IDs change if underlying data changes)"
        )
    
    counts = {p: 0 for p in PriorityLevel}
    for inc in result.incidents:
        counts[inc.priority] += 1
    
    data = IncidentsResponse(
        incidents=[incident],
        counts=counts,
    )
    
    return {"data": data, "meta": result.meta}


@router.get("/map", response_model=MapEnvelope, response_model_exclude_none=False)
def get_map(
    bbox: Optional[str] = Query(None, description="west,south,east,north"),
    days: int = Query(1, ge=1, le=10),
    mode: str = Query("auto", pattern="^(auto|live|demo)$"),
    scenario: str = Query("aligned", pattern="^(aligned|opposite_wind|no_coverage)$"),
    refresh: bool = Query(False),
):
    """Get all map layers in one call."""
    result = run_analysis(bbox=bbox, days=days, mode=mode, scenario=scenario, force_refresh=refresh)
    
    map_response = build_map_response(result)
    
    return {"data": map_response, "meta": result.meta}


@router.get("/summary", response_model=SummaryEnvelope, response_model_exclude_none=False)
def get_summary(
    bbox: Optional[str] = Query(None, description="west,south,east,north"),
    days: int = Query(1, ge=1, le=10),
    mode: str = Query("auto", pattern="^(auto|live|demo)$"),
    scenario: str = Query("aligned", pattern="^(aligned|opposite_wind|no_coverage)$"),
    refresh: bool = Query(False),
):
    """Get summary statistics."""
    result = run_analysis(bbox=bbox, days=days, mode=mode, scenario=scenario, force_refresh=refresh)
    
    summary = build_summary_response(result)
    
    return {"data": summary, "meta": result.meta}


@router.post("/refresh", response_model=RefreshEnvelope, response_model_exclude_none=False)
async def refresh_cache():
    """Clear cache and force refresh."""
    cache = get_cache()
    cleared = cache.clear()
    
    from app.schemas import IntegrationInfo, IntegrationSource
    return {"data": {"refreshed": True, "cleared_entries": cleared}, "meta": Meta(
        generated_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat().replace("+00:00", "Z"),
        data_mode=DataMode.AUTO,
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
    )}
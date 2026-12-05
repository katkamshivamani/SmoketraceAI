"""Data routes: fires, stations, weather, clusters, anomalies."""
from __future__ import annotations

from fastapi import APIRouter, Query, HTTPException
from typing import Optional
from app.core.pipeline import run_analysis
from app.schemas import (
    FiresResponse, FiresEnvelope,
    ClustersResponse, ClustersEnvelope,
    StationsResponse, StationsEnvelope,
    AnomaliesResponse, AnomaliesEnvelope,
    WeatherResponse, WeatherEnvelope,
    FireDetection, FireCluster, AirQualityRecord, AnomalyRecord, WeatherRecord,
    Meta, DataMode,
)
from app.integration.normalize import normalize_fires, normalize_air_quality, normalize_weather, normalize_clusters, normalize_anomalies
from app.integration.registry import get_registry
from app.config import get_settings, parse_bbox

router = APIRouter(prefix="/api", tags=["data"])


@router.get("/fires", response_model=FiresEnvelope, response_model_exclude_none=False)
def get_fires(
    bbox: Optional[str] = Query(None, description="west,south,east,north"),
    days: int = Query(1, ge=1, le=10),
    mode: str = Query("auto", pattern="^(auto|live|demo)$"),
    scenario: str = Query("aligned", pattern="^(aligned|opposite_wind|no_coverage)$"),
    refresh: bool = Query(False),
):
    """Get fire detections."""
    result = run_analysis(bbox=bbox, days=days, mode=mode, scenario=scenario, force_refresh=refresh)
    
    # Convert to response format
    fires_data = [f.model_dump() for f in result.fires]
    
    return {
        "data": {"fires": fires_data},
        "meta": result.meta,
    }


@router.get("/clusters", response_model=ClustersEnvelope, response_model_exclude_none=False)
def get_clusters(
    bbox: Optional[str] = Query(None, description="west,south,east,north"),
    days: int = Query(1, ge=1, le=10),
    mode: str = Query("auto", pattern="^(auto|live|demo)$"),
    scenario: str = Query("aligned", pattern="^(aligned|opposite_wind|no_coverage)$"),
    refresh: bool = Query(False),
):
    """Get fire clusters."""
    result = run_analysis(bbox=bbox, days=days, mode=mode, scenario=scenario, force_refresh=refresh)
    
    clusters_data = [c.model_dump() for c in result.clusters]
    
    return {
        "data": {"clusters": clusters_data},
        "meta": result.meta,
    }


@router.get("/stations", response_model=StationsEnvelope, response_model_exclude_none=False)
def get_stations(
    bbox: Optional[str] = Query(None, description="west,south,east,north"),
    days: int = Query(1, ge=1, le=10),
    mode: str = Query("auto", pattern="^(auto|live|demo)$"),
    scenario: str = Query("aligned", pattern="^(aligned|opposite_wind|no_coverage)$"),
    refresh: bool = Query(False),
):
    """Get air quality stations with latest readings."""
    result = run_analysis(bbox=bbox, days=days, mode=mode, scenario=scenario, force_refresh=refresh)
    
    # Group by station_id, parameter
    from collections import defaultdict
    station_groups = defaultdict(list)
    for aq in result.stations:
        station_groups[aq.station_id].append(aq)
    
    stations_summary = []
    for station_id, readings in station_groups.items():
        # Get latest per parameter
        latest_pm25 = None
        latest_pm10 = None
        is_anomaly = None
        anomaly_score = None
        station_name = None
        lat = None
        lon = None
        
        for r in readings:
            if station_name is None:
                station_name = r.station_name
                lat = r.latitude
                lon = r.longitude
            
            if r.parameter == "pm25":
                if latest_pm25 is None or r.observation_time > latest_pm25.observation_time:
                    latest_pm25 = r
            elif r.parameter == "pm10":
                if latest_pm10 is None or r.observation_time > latest_pm10.observation_time:
                    latest_pm10 = r
            
            if r.is_anomaly is True:
                is_anomaly = True
                anomaly_score = r.anomaly_score
            elif r.is_anomaly is not None and is_anomaly is None:
                is_anomaly = r.is_anomaly
                anomaly_score = r.anomaly_score
        
        stations_summary.append({
            "station_id": station_id,
            "station_name": station_name,
            "latitude": lat,
            "longitude": lon,
            "readings": [r.model_dump() for r in readings],
            "latest_pm25": latest_pm25.value if latest_pm25 else None,
            "latest_pm10": latest_pm10.value if latest_pm10 else None,
            "is_anomaly": is_anomaly,
            "anomaly_score": anomaly_score,
        })
    
    return {
        "data": {"stations": stations_summary},
        "meta": result.meta,
    }


@router.get("/anomalies", response_model=AnomaliesEnvelope, response_model_exclude_none=False)
def get_anomalies(
    bbox: Optional[str] = Query(None, description="west,south,east,north"),
    days: int = Query(1, ge=1, le=10),
    mode: str = Query("auto", pattern="^(auto|live|demo)$"),
    scenario: str = Query("aligned", pattern="^(aligned|opposite_wind|no_coverage)$"),
    refresh: bool = Query(False),
):
    """Get anomaly detections."""
    result = run_analysis(bbox=bbox, days=days, mode=mode, scenario=scenario, force_refresh=refresh)
    
    anomalies_data = [a.model_dump() for a in result.anomalies]
    
    return {
        "data": {"anomalies": anomalies_data},
        "meta": result.meta,
    }


@router.get("/weather", response_model=WeatherEnvelope, response_model_exclude_none=False)
def get_weather(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    mode: str = Query("auto", pattern="^(auto|live|demo)$"),
    scenario: str = Query("aligned", pattern="^(aligned|opposite_wind|no_coverage)$"),
    refresh: bool = Query(False),
):
    """Get weather for a specific location."""
    registry = get_registry()
    weather_func = registry.get("weather")
    settings = get_settings()
    
    weather_data = None
    source = "unavailable"
    warnings = []
    
    # Try Person 1 weather service (live-ish modes)
    if mode in ("auto", "live"):
        if weather_func:
            try:
                raw = registry.call_with_timeout(
                    "weather", lat, lon, timeout=settings.upstream_timeout_seconds
                )
                if raw:
                    from app.integration.normalize import normalize_weather
                    weather_list, norm_warnings = normalize_weather(raw)
                    warnings.extend(norm_warnings)
                    if weather_list:
                        weather_data = weather_list[0].model_dump()
                        source = "person1"
            except Exception as e:
                warnings.append(f"Weather fetch failed: {e}")
        else:
            warnings.append("Weather service not available")
    
    # Demo fallback for demo mode, or auto mode without live weather
    demo_record = None
    if weather_data is None and mode in ("auto", "demo"):
        from app.fixtures.demo_scenarios import get_demo_scenario
        from app.core.geo import haversine_km
        demo = get_demo_scenario(scenario)
        demo_weather = demo.get("weather") or []
        if demo_weather:
            demo_record = min(
                demo_weather,
                key=lambda r: haversine_km(lat, lon, r.latitude, r.longitude)
            )
            weather_data = demo_record.model_dump()
            source = "demo"
            if mode == "demo":
                warnings.append("Using synthetic demo weather data (DEMO_SYNTHETIC)")
            else:
                warnings.append("Weather service unavailable; using synthetic demo weather data")
    
    # Build minimal meta
    from datetime import datetime, timezone
    from app.schemas import IntegrationInfo, IntegrationSource
    from app.core.freshness import build_source_freshness, SourceType
    
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    if source == "demo":
        data_mode = DataMode.DEMO if mode == "demo" else DataMode.DEMO_FALLBACK
    elif weather_data:
        data_mode = DataMode.LIVE if mode == "live" else DataMode(mode)
    else:
        data_mode = DataMode(mode)
    
    sources = {}
    if demo_record is not None:
        sources["weather"] = build_source_freshness(
            SourceType.WEATHER, "Open-Meteo", [demo_record],
            latest_observation_time=demo_record.observation_time,
            fetched_at=now, is_cached=False, is_demo=True,
        )
    elif weather_data:
        sources["weather"] = build_source_freshness(
            SourceType.WEATHER, "Open-Meteo", [weather_data],
            latest_observation_time=weather_data.get("observation_time"),
            fetched_at=now, is_cached=False, is_demo=False,
        )
    
    meta = Meta(
        generated_at=now,
        data_mode=data_mode,
        sources=sources,
        integration=IntegrationInfo(
            fire_clustering=IntegrationSource.UNAVAILABLE,
            anomaly_detection=IntegrationSource.UNAVAILABLE,
            fires=IntegrationSource.UNAVAILABLE,
            air_quality=IntegrationSource.UNAVAILABLE,
            weather=IntegrationSource.PERSON1 if source == "person1" else (
                IntegrationSource.FALLBACK if source == "demo" else IntegrationSource.UNAVAILABLE
            ),
        ),
        warnings=warnings,
        disclaimer="Investigation-support only. Potential relationships are not proof of causation.",
    )
    
    return {
        "data": {"weather": weather_data},
        "meta": meta,
    }
"""
FastAPI Router for Data Integration Endpoints (prefix: /api/data)
All endpoints return standardized JSON envelopes matching DATA_CONTRACTS.md.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple, Union

from fastapi import APIRouter, HTTPException, Query, Body
from pydantic import BaseModel

from app.config import settings
from app.schemas.observations import (
    DataSnapshot,
    FetchResult,
    FireRecord,
    AirQualityRecord,
    WeatherRecord,
    SourceMeta,
)
from app.services.ingestion import (
    get_snapshot,
    fires_df,
    air_quality_df,
    weather_df,
    stations_df,
)
from app.services.firms import get_fires
from app.services.openaq import get_air_quality, list_stations
from app.services.weather import get_weather, get_historical_weather


router = APIRouter(prefix="/api/data", tags=["Data Integration"])


class WeatherPointsRequest(BaseModel):
    points: List[Dict[str, float]]


class HealthResponse(BaseModel):
    firms_configured: bool
    openaq_configured: bool
    use_mock_data: bool
    last_fetch_status: Dict[str, str]


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    """Health check endpoint showing API key configuration and mock mode status."""
    return HealthResponse(
        firms_configured=bool(settings.FIRMS_MAP_KEY),
        openaq_configured=bool(settings.OPENAQ_API_KEY),
        use_mock_data=settings.USE_MOCK_DATA,
        last_fetch_status={
            "fires": "unknown",
            "air_quality": "unknown",
            "weather": "unknown",
        },
    )


def parse_bbox(bbox_str: str) -> Tuple[float, float, float, float]:
    """Parse bbox query string 'west,south,east,north' into tuple."""
    try:
        parts = [float(x.strip()) for x in bbox_str.split(",")]
        if len(parts) != 4:
            raise ValueError("BBOX must contain exactly 4 comma-separated values: west,south,east,north")
        west, south, east, north = parts
        if not (-180 <= west <= 180 and -180 <= east <= 180 and -90 <= south <= 90 and -90 <= north <= 90):
            raise ValueError("Coordinates out of valid range")
        if west >= east or south >= north:
            raise ValueError("Invalid bbox: west < east and south < north required")
        return west, south, east, north
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"Invalid bbox parameter: {str(e)}")


@router.get("/fires", response_model=FetchResult[FireRecord])
def fires_endpoint(
    bbox: str = Query(default="68.0,6.0,98.0,36.0", description="Bounding box as 'west,south,east,north'"),
    days: int = Query(default=1, ge=1, le=30, description="Number of days of FIRMS data to retrieve (1-30; >5 days auto-chunks into 5-day API blocks)"),
    source: str = Query(default="VIIRS_NOAA20_NRT", description="FIRMS source(s), comma-separated"),
) -> FetchResult[FireRecord]:
    """
    Get satellite fire detections from NASA FIRMS.
    
    Returns FetchResult[FireRecord] envelope with records and metadata.
    """
    bbox_tuple = parse_bbox(bbox)
    sources = [s.strip() for s in source.split(",") if s.strip()]
    
    result = get_fires(bbox=bbox_tuple, days=days, source=sources)
    return result


@router.get("/air-quality", response_model=FetchResult[AirQualityRecord])
def air_quality_endpoint(
    bbox: str = Query(default="68.0,6.0,98.0,36.0", description="Bounding box as 'west,south,east,north'"),
    parameter: str = Query(default="pm25", description="Parameter: 'pm25' or 'pm10' or 'pm25,pm10'"),
) -> FetchResult[AirQualityRecord]:
    """
    Get ground air quality measurements from OpenAQ.
    
    Returns FetchResult[AirQualityRecord] envelope with records and metadata.
    """
    bbox_tuple = parse_bbox(bbox)
    params = tuple(p.strip() for p in parameter.split(",") if p.strip())
    if not params:
        params = ("pm25",)
    
    result = get_air_quality(bbox=bbox_tuple, parameters=params)
    return result


@router.get("/stations", response_model=List[Dict[str, Any]])
def stations_endpoint(
    bbox: str = Query(default="68.0,6.0,98.0,36.0", description="Bounding box as 'west,south,east,north'"),
) -> List[Dict[str, Any]]:
    """
    List OpenAQ monitoring stations within bounding box that have PM2.5/PM10 data.
    
    Returns station metadata useful for selecting demo regions and frontend map markers.
    """
    bbox_tuple = parse_bbox(bbox)
    stations = list_stations(bbox=bbox_tuple)
    return stations


@router.get("/weather", response_model=FetchResult[WeatherRecord])
def weather_endpoint_get(
    lat: float = Query(..., ge=-90.0, le=90.0, description="Latitude"),
    lon: float = Query(..., ge=-180.0, le=180.0, description="Longitude"),
) -> FetchResult[WeatherRecord]:
    """
    Get current weather for a single coordinate from Open-Meteo.
    
    Returns FetchResult[WeatherRecord] envelope.
    """
    result = get_weather(points=[(lat, lon)])
    return result


@router.post("/weather", response_model=FetchResult[WeatherRecord])
def weather_endpoint_post(
    request: WeatherPointsRequest = Body(...),
) -> FetchResult[WeatherRecord]:
    """
    Get current weather for multiple coordinates from Open-Meteo (batch request).
    
    Body: {"points": [{"lat": 12.97, "lon": 77.59}, ...]}
    
    Returns FetchResult[WeatherRecord] envelope with records for each point.
    """
    points = [(p["lat"], p["lon"]) for p in request.points if "lat" in p and "lon" in p]
    if not points:
        raise HTTPException(status_code=400, detail="At least one valid point with lat/lon required")
    
    result = get_weather(points=points)
    return result


@router.get("/snapshot", response_model=DataSnapshot)
def snapshot_endpoint(
    bbox: str = Query(default="68.0,6.0,98.0,36.0", description="Bounding box as 'west,south,east,north'"),
    days: int = Query(default=1, ge=1, le=30, description="Number of days of FIRMS data (1-30; >5 auto-chunks)"),
) -> DataSnapshot:
    """
    Get unified data snapshot: fires + air quality + weather in single call.
    
    This is the primary endpoint for the frontend dashboard (Person 4)
    and risk engine (Person 3).
    
    Returns DataSnapshot with all three data sources and fetch metadata.
    """
    bbox_tuple = parse_bbox(bbox)
    snapshot = get_snapshot(bbox=bbox_tuple, days=days)
    return snapshot


@router.get("/freshness", response_model=Dict[str, SourceMeta])
def freshness_endpoint() -> Dict[str, SourceMeta]:
    """
    Get freshness metadata for all three data sources.
    
    Used by frontend for "data freshness badges" showing last update times.
    Performs lightweight fetch of each source to check status.
    """
    bbox = settings.DEFAULT_BBOX
    
    # Fire freshness
    fires_res = get_fires(bbox=bbox, days=1)
    
    # AQ freshness
    aq_res = get_air_quality(bbox=bbox)
    
    # Weather freshness (default to bbox center)
    center_lat = (bbox[0] + bbox[2]) / 2
    center_lon = (bbox[1] + bbox[3]) / 2
    weather_res = get_weather(points=[(center_lat, center_lon)])
    
    return {
        "fires": fires_res.meta,
        "air_quality": aq_res.meta,
        "weather": weather_res.meta,
    }


@router.get("/historical-weather", response_model=FetchResult[WeatherRecord])
def historical_weather_endpoint(
    lat: float = Query(..., ge=-90.0, le=90.0, description="Latitude"),
    lon: float = Query(..., ge=-180.0, le=180.0, description="Longitude"),
    start_date: str = Query(..., description="Start date in YYYY-MM-DD format"),
    end_date: str = Query(..., description="End date in YYYY-MM-DD format"),
) -> FetchResult[WeatherRecord]:
    """
    Get historical weather data for a coordinate from Open-Meteo historical API.
    
    Returns FetchResult[WeatherRecord] envelope with hourly historical records.
    """
    result = get_historical_weather(lat=lat, lon=lon, start_date=start_date, end_date=end_date)
    return result

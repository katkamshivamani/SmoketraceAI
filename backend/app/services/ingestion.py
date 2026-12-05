"""
Orchestration layer: combine fires, air quality, and weather into unified snapshots.
Provides helper functions returning pandas DataFrames for ML (Person 2) and risk engine (Person 3).
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple, Union
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd

from app.config import settings
from app.schemas.observations import (
    AirQualityRecord,
    DataSnapshot,
    FetchResult,
    FireRecord,
    WeatherRecord,
)
from app.services.firms import get_fires
from app.services.openaq import get_air_quality, list_stations
from app.services.weather import get_weather


def get_snapshot(
    bbox: Tuple[float, float, float, float] = (68.0, 6.0, 98.0, 36.0),
    days: int = 1,
) -> DataSnapshot:
    """
    Fetch fire detections, air quality, and weather in parallel.
    Then fetch weather for air quality station coordinates.
    
    Returns:
        DataSnapshot containing all three data sources with metadata.
    """
    fetched_at = datetime.now(timezone.utc)

    # 1. Parallel fetch: Fires + AQ
    with ThreadPoolExecutor(max_workers=2) as executor:
        future_fires = executor.submit(get_fires, bbox, days)
        future_aq = executor.submit(get_air_quality, bbox)

        fires_result: FetchResult[FireRecord] = future_fires.result()
        aq_result: FetchResult[AirQualityRecord] = future_aq.result()

    # 2. Determine weather points: AQ station locations + fire cluster centroids
    weather_points: List[Tuple[float, float]] = []

    # Add AQ station coordinates
    for rec in aq_result.records:
        weather_points.append((rec.latitude, rec.longitude))

    # Add fire cluster centroid (approximate center of fire detections)
    if fires_result.records:
        lats = [r.latitude for r in fires_result.records]
        lons = [r.longitude for r in fires_result.records]
        centroid = (sum(lats) / len(lats), sum(lons) / len(lons))
        if centroid not in weather_points:
            weather_points.append(centroid)

    # If no AQ stations and no fires, use bbox center
    if not weather_points:
        west, south, east, north = bbox
        weather_points.append(((west + east) / 2, (south + north) / 2))

    # 3. Fetch weather for points
    weather_result: FetchResult[WeatherRecord] = get_weather(weather_points)

    # 4. Construct snapshot
    snapshot = DataSnapshot(
        bbox=list(bbox),
        fires=fires_result,
        air_quality=aq_result,
        weather=weather_result,
        generated_at=fetched_at,
    )

    return snapshot


def fires_df(
    bbox: Tuple[float, float, float, float] = (68.0, 6.0, 98.0, 36.0),
    days: int = 1,
) -> pd.DataFrame:
    """
    Convenience function for Person 2 (ML): returns fire records as DataFrame.
    Columns include all FireRecord fields; datetimes are tz-aware UTC.
    """
    result = get_fires(bbox, days)
    return result.to_dataframe()


def air_quality_df(
    bbox: Tuple[float, float, float, float] = (68.0, 6.0, 98.0, 36.0),
    parameters: Tuple[str, ...] = ("pm25", "pm10"),
) -> pd.DataFrame:
    """
    Convenience function for Person 2 (ML): returns AQ records as DataFrame.
    Columns include all AirQualityRecord fields; datetimes are tz-aware UTC.
    """
    result = get_air_quality(bbox, parameters)
    return result.to_dataframe()


def weather_df(
    points: List[Tuple[float, float]],
) -> pd.DataFrame:
    """
    Convenience function for Person 2/3: returns weather records as DataFrame.
    Columns include all WeatherRecord fields; datetimes are tz-aware UTC.
    """
    result = get_weather(points)
    return result.to_dataframe()


def stations_df(
    bbox: Tuple[float, float, float, float] = (68.0, 6.0, 98.0, 36.0),
) -> pd.DataFrame:
    """
    Returns station metadata as DataFrame for Person 3/4.
    """
    stations = list_stations(bbox)
    if not stations:
        return pd.DataFrame()
    return pd.DataFrame(stations)


def get_snapshot_with_extra_weather(
    bbox: Tuple[float, float, float, float] = (68.0, 6.0, 98.0, 36.0),
    days: int = 1,
    extra_weather_points: Optional[List[Tuple[float, float]]] = None,
) -> DataSnapshot:
    """
    Extended snapshot allowing caller (Person 3) to pass additional weather points
    (e.g., fire cluster centroids from DBSCAN).
    """
    fetched_at = datetime.now(timezone.utc)

    with ThreadPoolExecutor(max_workers=2) as executor:
        future_fires = executor.submit(get_fires, bbox, days)
        future_aq = executor.submit(get_air_quality, bbox)

        fires_result = future_fires.result()
        aq_result = future_aq.result()

    weather_points: List[Tuple[float, float]] = []

    for rec in aq_result.records:
        weather_points.append((rec.latitude, rec.longitude))

    if extra_weather_points:
        for pt in extra_weather_points:
            if pt not in weather_points:
                weather_points.append(pt)

    if fires_result.records and not extra_weather_points:
        lats = [r.latitude for r in fires_result.records]
        lons = [r.longitude for r in fires_result.records]
        centroid = (sum(lats) / len(lats), sum(lons) / len(lons))
        if centroid not in weather_points:
            weather_points.append(centroid)

    if not weather_points:
        west, south, east, north = bbox
        weather_points.append(((west + east) / 2, (south + north) / 2))

    weather_result = get_weather(weather_points)

    return DataSnapshot(
        bbox=list(bbox),
        fires=fires_result,
        air_quality=aq_result,
        weather=weather_result,
        generated_at=fetched_at,
    )

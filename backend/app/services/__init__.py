"""
Backend Services Package - Data Integration Layer

Exports all public service functions for Person 2 (ML) and Person 3 (Backend/Geospatial).
"""

from app.services.firms import get_fires
from app.services.openaq import get_air_quality, list_stations
from app.services.weather import get_weather, get_historical_weather
from app.services.ingestion import (
    get_snapshot,
    get_snapshot_with_extra_weather,
    fires_df,
    air_quality_df,
    weather_df,
    stations_df,
)
from app.services.common import safe_http_get, parse_utc_datetime, is_valid_coordinate, build_source_meta
from app.services.cache import get_cached_data, set_cached_data, clear_cache
from app.services.mock_data import (
    get_mock_fires,
    get_mock_air_quality,
    get_mock_weather,
    get_mock_station_history,
)

__all__ = [
    # Core ingestion API
    "get_snapshot",
    "get_snapshot_with_extra_weather",
    "fires_df",
    "air_quality_df",
    "weather_df",
    "stations_df",
    # Individual source APIs
    "get_fires",
    "get_air_quality",
    "list_stations",
    "get_weather",
    "get_historical_weather",
    # Common utilities
    "safe_http_get",
    "parse_utc_datetime",
    "is_valid_coordinate",
    "build_source_meta",
    # Cache utilities
    "get_cached_data",
    "set_cached_data",
    "clear_cache",
    # Mock data (for testing)
    "get_mock_fires",
    "get_mock_air_quality",
    "get_mock_weather",
    "get_mock_station_history",
]

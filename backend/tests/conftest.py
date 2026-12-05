"""
Pytest configuration and shared fixtures.
"""

import pytest
from datetime import datetime, timezone, timedelta
from typing import Generator
import pandas as pd


@pytest.fixture(scope="session")
def mock_datetime() -> datetime:
    """Fixed datetime for reproducible tests."""
    return datetime(2026, 12, 5, 9, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def sample_fire_record() -> dict:
    """Sample fire record dict for testing."""
    return {
        "source": "NASA_FIRMS_VIIRS_NOAA20_NRT",
        "latitude": 12.9716,
        "longitude": 77.5946,
        "observation_time": "2026-12-05T08:30:00Z",
        "frp": 15.2,
        "confidence": "nominal",
        "confidence_raw": 65,
        "satellite": "NOAA-20",
        "instrument": "VIIRS",
        "daynight": "D",
        "raw": {"bright_ti4": 320.1, "scan": 0.4, "track": 0.4},
    }


@pytest.fixture
def sample_aq_record() -> dict:
    """Sample air quality record dict for testing."""
    return {
        "source": "OpenAQ",
        "station_id": "openaq-test-001",
        "station_name": "Test Station",
        "latitude": 12.9716,
        "longitude": 77.5946,
        "parameter": "pm25",
        "value": 45.5,
        "unit": "ug/m3",
        "observation_time": "2026-12-05T09:00:00Z",
        "fetched_at": "2026-12-05T09:15:00Z",
        "provider_ids": {"location_id": 123, "sensor_id": 456},
        "raw": {},
    }


@pytest.fixture
def sample_weather_record() -> dict:
    """Sample weather record dict for testing."""
    return {
        "source": "Open-Meteo",
        "latitude": 12.9716,
        "longitude": 77.5946,
        "wind_speed_10m": 12.5,
        "wind_direction_10m": 240.0,
        "wind_toward_deg": 60.0,
        "temperature_2m": 28.4,
        "precipitation": 0.0,
        "observation_time": "2026-12-05T09:00:00Z",
        "fetched_at": "2026-12-05T09:15:00Z",
        "hourly": [],
        "raw": {},
    }

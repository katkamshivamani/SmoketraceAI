"""
Tests for Weather integration (services/weather.py) with mocked HTTP.
"""

import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch, MagicMock

from app.services.weather import get_weather, get_historical_weather, get_mock_weather, calculate_wind_toward, grid_round_point
from app.config import settings
from app.schemas.observations import FetchResult, WeatherRecord, SourceMeta


class TestCalculateWindToward:
    def test_cardinal_directions(self):
        assert calculate_wind_toward(0) == 180.0    # N -> S
        assert calculate_wind_toward(90) == 270.0   # E -> W
        assert calculate_wind_toward(180) == 0.0    # S -> N
        assert calculate_wind_toward(270) == 90.0   # W -> E
    
    def test_wrap_around(self):
        assert calculate_wind_toward(360) == 180.0
        assert calculate_wind_toward(359) == 179.0
        assert calculate_wind_toward(181) == 1.0


class TestGridRoundPoint:
    def test_rounding(self):
        lat, lon = grid_round_point(12.9716, 77.5946, precision=1)
        assert lat == 13.0
        assert lon == 77.6
    
    def test_precision_2(self):
        lat, lon = grid_round_point(12.9716, 77.5946, precision=2)
        assert lat == 12.97
        assert lon == 77.59


class TestGetMockWeather:
    def test_mock_weather_single_point(self):
        result = get_mock_weather(points=[(12.97, 77.59)])
        assert isinstance(result, FetchResult)
        assert len(result.records) == 1
        assert result.meta.status == "mock"
        assert result.records[0].wind_direction_10m == 315.0
        assert result.records[0].wind_toward_deg == 135.0
        assert result.records[0].hourly is not None
        assert len(result.records[0].hourly) == 6

    def test_mock_weather_multiple_points(self):
        points = [(12.97, 77.59), (13.0, 77.6), (12.95, 77.55)]
        result = get_mock_weather(points=points)
        assert len(result.records) == 3
        for r in result.records:
            assert r.wind_direction_10m == 315.0


class TestGetWeather:
    @patch("app.services.weather.settings")
    def test_get_weather_mock_mode(self, mock_settings):
        mock_settings.USE_MOCK_DATA = True
        mock_settings.WEATHER_DELAY_THRESHOLD_HOURS = 1.0
        mock_settings.CACHE_TTL_WEATHER_SEC = 1800
        
        result = get_weather(points=[(12.97, 77.59)])
        assert result.meta.status == "mock"
        assert len(result.records) == 1

    @patch("app.services.weather.settings")
    @patch("app.services.weather.safe_http_get")
    def test_get_weather_success_single(self, mock_http, mock_settings):
        mock_settings.USE_MOCK_DATA = False
        mock_settings.WEATHER_DELAY_THRESHOLD_HOURS = 1.0
        mock_settings.CACHE_TTL_WEATHER_SEC = 1800
        
        # Use a recent timestamp to avoid delay threshold
        recent_time = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        next_hour = (datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)).isoformat().replace("+00:00", "Z")
        
        api_response = {
            "latitude": 12.97,
            "longitude": 77.59,
            "current": {
                "time": recent_time,
                "temperature_2m": 28.4,
                "wind_speed_10m": 12.5,
                "wind_direction_10m": 240.0,
                "precipitation": 0.0,
            },
            "hourly": {
                "time": [recent_time, next_hour],
                "temperature_2m": [28.4, 28.6],
                "wind_speed_10m": [12.5, 13.0],
                "wind_direction_10m": [240.0, 242.0],
                "precipitation": [0.0, 0.0],
            }
        }
        
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = api_response
        mock_http.return_value = (mock_resp, None)
        
        with patch("app.services.weather.get_cached_data", return_value=None):
            with patch("app.services.weather.set_cached_data") as mock_cache:
                result = get_weather(points=[(12.97, 77.59)])
                
        assert result.meta.status == "live"
        assert len(result.records) == 1
        rec = result.records[0]
        assert rec.wind_speed_10m == 12.5
        assert rec.wind_direction_10m == 240.0
        assert rec.wind_toward_deg == 60.0  # (240 + 180) % 360
        assert rec.temperature_2m == 28.4
        assert rec.hourly is not None
        assert len(rec.hourly) == 2
        mock_cache.assert_called_once()

    @patch("app.services.weather.settings")
    @patch("app.services.weather.safe_http_get")
    def test_get_weather_batch_multiple(self, mock_http, mock_settings):
        mock_settings.USE_MOCK_DATA = False
        mock_settings.WEATHER_DELAY_THRESHOLD_HOURS = 1.0
        mock_settings.CACHE_TTL_WEATHER_SEC = 1800
        
        # Open-Meteo returns list of responses for multiple coordinates
        # Use points > 0.1 degree apart to avoid grid rounding collision
        api_response = [
            {
                "latitude": 12.97,
                "longitude": 77.59,
                "current": {"time": "2026-12-05T09:00:00Z", "temperature_2m": 28.4, "wind_speed_10m": 12.5, "wind_direction_10m": 240.0, "precipitation": 0.0},
                "hourly": {"time": [], "temperature_2m": [], "wind_speed_10m": [], "wind_direction_10m": [], "precipitation": []},
            },
            {
                "latitude": 13.2,
                "longitude": 77.8,
                "current": {"time": "2026-12-05T09:00:00Z", "temperature_2m": 27.8, "wind_speed_10m": 10.2, "wind_direction_10m": 220.0, "precipitation": 0.0},
                "hourly": {"time": [], "temperature_2m": [], "wind_speed_10m": [], "wind_direction_10m": [], "precipitation": []},
            },
        ]
        
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = api_response
        mock_http.return_value = (mock_resp, None)
        
        with patch("app.services.weather.get_cached_data", return_value=None):
            with patch("app.services.weather.set_cached_data"):
                result = get_weather(points=[(12.97, 77.59), (13.2, 77.8)])
                
        assert len(result.records) == 2
        assert result.records[0].temperature_2m == 28.4
        assert result.records[1].temperature_2m == 27.8
        assert result.records[1].wind_toward_deg == 40.0  # (220 + 180) % 360

    @patch("app.services.weather.settings")
    @patch("app.services.weather.safe_http_get")
    def test_get_weather_invalid_points_filtered(self, mock_http, mock_settings):
        mock_settings.USE_MOCK_DATA = False
        mock_settings.WEATHER_DELAY_THRESHOLD_HOURS = 1.0
        mock_settings.CACHE_TTL_WEATHER_SEC = 1800
        
        api_response = {
            "latitude": 12.97,
            "longitude": 77.59,
            "current": {"time": "2026-12-05T09:00:00Z", "temperature_2m": 28.4, "wind_speed_10m": 12.5, "wind_direction_10m": 240.0, "precipitation": 0.0},
            "hourly": {"time": [], "temperature_2m": [], "wind_speed_10m": [], "wind_direction_10m": [], "precipitation": []},
        }
        
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = api_response
        mock_http.return_value = (mock_resp, None)
        
        # Pass one valid and one invalid point
        with patch("app.services.weather.get_cached_data", return_value=None):
            with patch("app.services.weather.set_cached_data"):
                result = get_weather(points=[(12.97, 77.59), (999, 0), (-100, 200)])
                
        assert len(result.records) == 1  # Only valid point processed

    @patch("app.services.weather.settings")
    @patch("app.services.weather.safe_http_get")
    def test_get_weather_api_error_fallback_cache(self, mock_http, mock_settings):
        mock_settings.USE_MOCK_DATA = False
        mock_settings.WEATHER_DELAY_THRESHOLD_HOURS = 1.0
        mock_settings.CACHE_TTL_WEATHER_SEC = 1800
        
        mock_http.return_value = (None, "Connection timeout")
        
        cached = {
            "records": [{
                "source": "Open-Meteo",
                "latitude": 12.97,
                "longitude": 77.59,
                "wind_speed_10m": 12.5,
                "wind_direction_10m": 240.0,
                "wind_toward_deg": 60.0,
                "temperature_2m": 28.4,
                "precipitation": 0.0,
                "observation_time": "2026-12-05T09:00:00Z",
                "fetched_at": datetime.now(timezone.utc).isoformat(),
                "hourly": [],
                "raw": {}
            }],
            "meta": {
                "source": "Open-Meteo",
                "fetched_at": datetime.now(timezone.utc).isoformat(),
                "status": "live",
                "newest_observation_time": "2026-12-05T09:00:00Z",
                "age_minutes": 30.0,
                "record_count": 1,
                "dropped_count": 0,
                "warnings": [],
                "error": None,
                "message": "Cached"
            }
        }
        
        with patch("app.services.weather.get_cached_data", return_value=cached):
            result = get_weather(points=[(12.97, 77.59)])
            assert result.meta.status == "cached"
            assert any("cached" in w.lower() for w in result.meta.warnings)


class TestGetHistoricalWeather:
    @patch("app.services.weather.safe_http_get")
    def test_historical_weather_success(self, mock_http):
        api_response = {
            "hourly": {
                "time": ["2026-12-01T00:00:00Z", "2026-12-01T01:00:00Z"],
                "temperature_2m": [25.0, 24.5],
                "wind_speed_10m": [10.0, 11.0],
                "wind_direction_10m": [200.0, 210.0],
                "precipitation": [0.0, 0.0],
            }
        }
        
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = api_response
        mock_http.return_value = (mock_resp, None)
        
        result = get_historical_weather(lat=12.97, lon=77.59, start_date="2026-12-01", end_date="2026-12-01")
        
        assert result.meta.status == "historical"
        assert len(result.records) == 2
        assert result.records[0].wind_toward_deg == 20.0  # (200 + 180) % 360
        assert result.records[1].wind_toward_deg == 30.0  # (210 + 180) % 360
        assert all(r.source == "Open-Meteo_Historical" for r in result.records)

    def test_historical_weather_invalid_coords(self):
        result = get_historical_weather(lat=999, lon=0, start_date="2026-12-01", end_date="2026-12-01")
        assert result.meta.status == "unavailable"
        assert "Invalid coordinates" in result.meta.error


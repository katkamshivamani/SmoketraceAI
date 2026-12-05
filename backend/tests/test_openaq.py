"""
Tests for OpenAQ integration (services/openaq.py) with mocked HTTP.
"""

import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch, MagicMock
import pandas as pd

from app.services.openaq import get_air_quality, list_stations, get_mock_air_quality
from app.config import settings
from app.schemas.observations import FetchResult, AirQualityRecord, SourceMeta


class TestGetMockAirQuality:
    def test_mock_aq_returns_records(self):
        result = get_mock_air_quality()
        assert isinstance(result, FetchResult)
        assert len(result.records) == 3  # 3 active stations (1 stale skipped)
        assert result.meta.status == "mock"
        assert any("SYNTHETIC" in w for w in result.meta.warnings)
        assert any("elevated" in w.lower() or "spike" in w.lower() for w in result.meta.warnings)
        
        # Find spiked station
        spiked = [r for r in result.records if r.value > 100]
        assert len(spiked) == 1
        assert spiked[0].value == 148.5
        assert spiked[0].parameter == "pm25"


class TestGetAirQuality:
    @patch("app.services.openaq.settings")
    def test_get_aq_mock_mode(self, mock_settings):
        mock_settings.USE_MOCK_DATA = True
        mock_settings.OPENAQ_API_KEY = ""
        mock_settings.AQ_DELAY_THRESHOLD_HOURS = 2.0
        mock_settings.CACHE_TTL_AQ_SEC = 600
        
        result = get_air_quality()
        assert result.meta.status == "mock"
        assert len(result.records) == 3

    @patch("app.services.openaq.settings")
    @patch("app.services.openaq.safe_http_get")
    def test_get_aq_no_api_key(self, mock_http, mock_settings):
        mock_settings.USE_MOCK_DATA = False
        mock_settings.OPENAQ_API_KEY = ""
        mock_settings.AQ_DELAY_THRESHOLD_HOURS = 2.0
        mock_settings.CACHE_TTL_AQ_SEC = 600
        
        with patch("app.services.openaq.get_cached_data", return_value=None):
            result = get_air_quality()
            assert result.meta.status == "unavailable"
            assert "OPENAQ_API_KEY is missing" in result.meta.error

    @patch("app.services.openaq.settings")
    @patch("app.services.openaq.safe_http_get")
    def test_get_aq_success(self, mock_http, mock_settings):
        mock_settings.USE_MOCK_DATA = False
        mock_settings.OPENAQ_API_KEY = "TEST_KEY"
        mock_settings.AQ_DELAY_THRESHOLD_HOURS = 2.0
        mock_settings.CACHE_TTL_AQ_SEC = 600
        
        # Use a recent timestamp to avoid delay threshold
        recent_time = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        
        # Mock locations response
        loc_response = {
            "results": [{
                "id": 3841,
                "name": "Bengaluru Silk Board",
                "coordinates": {"latitude": 12.9172, "longitude": 77.6228},
                "sensors": [{"id": 10243, "parameter": {"name": "pm25", "units": "µg/m³"}}],
            }]
        }
        
        # Mock latest measurements response
        meas_response = {
            "results": [{
                "parameter": {"name": "pm25", "units": "µg/m³"},
                "value": 45.5,
                "datetime": {"utc": recent_time},
                "sensorId": 10243,
            }]
        }
        
        mock_resp1 = MagicMock()
        mock_resp1.status_code = 200
        mock_resp1.json.return_value = loc_response
        
        mock_resp2 = MagicMock()
        mock_resp2.status_code = 200
        mock_resp2.json.return_value = meas_response
        
        mock_http.side_effect = [(mock_resp1, None), (mock_resp2, None)]
        
        with patch("app.services.openaq.get_cached_data", return_value=None):
            with patch("app.services.openaq.set_cached_data") as mock_cache:
                result = get_air_quality(bbox=(77.0, 12.0, 78.0, 13.0))
                
        assert result.meta.status == "live"
        assert len(result.records) == 1
        assert result.records[0].value == 45.5
        assert result.records[0].unit == "ug/m3"
        assert result.records[0].parameter == "pm25"
        mock_cache.assert_called_once()

    @patch("app.services.openaq.settings")
    @patch("app.services.openaq.safe_http_get")
    def test_get_aq_drops_invalid_values(self, mock_http, mock_settings):
        mock_settings.USE_MOCK_DATA = False
        mock_settings.OPENAQ_API_KEY = "TEST_KEY"
        mock_settings.AQ_DELAY_THRESHOLD_HOURS = 2.0
        mock_settings.CACHE_TTL_AQ_SEC = 600
        
        loc_response = {"results": [{"id": 1, "name": "Test", "coordinates": {"latitude": 12.97, "longitude": 77.59}, "sensors": [{"id": 1, "parameter": {"name": "pm25", "units": "ug/m3"}}]}]}
        
        # One valid, one negative, one too high, one None
        meas_response = {
            "results": [
                {"parameter": {"name": "pm25", "units": "ug/m3"}, "value": 45.5, "datetime": {"utc": "2026-12-05T09:00:00Z"}, "sensorId": 1},
                {"parameter": {"name": "pm25", "units": "ug/m3"}, "value": -10, "datetime": {"utc": "2026-12-05T09:00:00Z"}, "sensorId": 1},
                {"parameter": {"name": "pm25", "units": "ug/m3"}, "value": 5000, "datetime": {"utc": "2026-12-05T09:00:00Z"}, "sensorId": 1},
                {"parameter": {"name": "pm25", "units": "ug/m3"}, "value": None, "datetime": {"utc": "2026-12-05T09:00:00Z"}, "sensorId": 1},
            ]
        }
        
        mock_resp1 = MagicMock()
        mock_resp1.status_code = 200
        mock_resp1.json.return_value = loc_response
        
        mock_resp2 = MagicMock()
        mock_resp2.status_code = 200
        mock_resp2.json.return_value = meas_response
        
        mock_http.side_effect = [(mock_resp1, None), (mock_resp2, None)]
        
        with patch("app.services.openaq.get_cached_data", return_value=None):
            with patch("app.services.openaq.set_cached_data"):
                result = get_air_quality()
                
        assert len(result.records) == 1
        assert result.meta.dropped_count == 3
        assert any("suspicious" in w.lower() for w in result.meta.warnings)

    @patch("app.services.openaq.settings")
    @patch("app.services.openaq.safe_http_get")
    def test_get_aq_skips_stale(self, mock_http, mock_settings):
        mock_settings.USE_MOCK_DATA = False
        mock_settings.OPENAQ_API_KEY = "TEST_KEY"
        mock_settings.AQ_DELAY_THRESHOLD_HOURS = 2.0
        mock_settings.CACHE_TTL_AQ_SEC = 600
        
        loc_response = {"results": [{"id": 1, "name": "Test", "coordinates": {"latitude": 12.97, "longitude": 77.59}, "sensors": [{"id": 1, "parameter": {"name": "pm25", "units": "ug/m3"}}]}]}
        
        # Old measurement (10 hours ago)
        old_time = (datetime.now(timezone.utc) - timedelta(hours=10)).isoformat().replace("+00:00", "Z")
        meas_response = {
            "results": [{"parameter": {"name": "pm25", "units": "ug/m3"}, "value": 45.5, "datetime": {"utc": old_time}, "sensorId": 1}]
        }
        
        mock_resp1 = MagicMock()
        mock_resp1.status_code = 200
        mock_resp1.json.return_value = loc_response
        
        mock_resp2 = MagicMock()
        mock_resp2.status_code = 200
        mock_resp2.json.return_value = meas_response
        
        mock_http.side_effect = [(mock_resp1, None), (mock_resp2, None)]
        
        with patch("app.services.openaq.get_cached_data", return_value=None):
            with patch("app.services.openaq.set_cached_data"):
                result = get_air_quality(max_age_hours=6.0)
                
        assert len(result.records) == 0
        assert any("Skipped" in w for w in result.meta.warnings)

    @patch("app.services.openaq.settings")
    @patch("app.services.openaq.safe_http_get")
    def test_get_aq_deduplication(self, mock_http, mock_settings):
        mock_settings.USE_MOCK_DATA = False
        mock_settings.OPENAQ_API_KEY = "TEST_KEY"
        mock_settings.AQ_DELAY_THRESHOLD_HOURS = 2.0
        mock_settings.CACHE_TTL_AQ_SEC = 600
        
        # Use a recent timestamp to avoid delay threshold
        recent_time = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        
        loc_response = {"results": [{"id": 1, "name": "Test", "coordinates": {"latitude": 12.97, "longitude": 77.59}, "sensors": [{"id": 1, "parameter": {"name": "pm25", "units": "ug/m3"}}]}]}
        
        meas_response = {
            "results": [
                {"parameter": {"name": "pm25", "units": "ug/m3"}, "value": 45.5, "datetime": {"utc": recent_time}, "sensorId": 1},
                {"parameter": {"name": "pm25", "units": "ug/m3"}, "value": 46.0, "datetime": {"utc": recent_time}, "sensorId": 1},  # Same time
            ]
        }
        
        mock_resp1 = MagicMock()
        mock_resp1.status_code = 200
        mock_resp1.json.return_value = loc_response
        
        mock_resp2 = MagicMock()
        mock_resp2.status_code = 200
        mock_resp2.json.return_value = meas_response
        
        mock_http.side_effect = [(mock_resp1, None), (mock_resp2, None)]
        
        with patch("app.services.openaq.get_cached_data", return_value=None):
            with patch("app.services.openaq.set_cached_data"):
                result = get_air_quality()
                
        assert len(result.records) == 1  # Second one deduplicated
        assert result.meta.dropped_count == 1

    @patch("app.services.openaq.settings")
    @patch("app.services.openaq.safe_http_get")
    def test_list_stations(self, mock_http, mock_settings):
        mock_settings.USE_MOCK_DATA = False
        mock_settings.OPENAQ_API_KEY = "TEST_KEY"
        
        loc_response = {
            "results": [{
                "id": 3841,
                "name": "Bengaluru Silk Board",
                "coordinates": {"latitude": 12.9172, "longitude": 77.6228},
                "sensors": [{"parameter": {"name": "pm25"}}, {"parameter": {"name": "pm10"}}],
            }]
        }
        
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = loc_response
        mock_http.return_value = (mock_resp, None)
        
        stations = list_stations()
        
        assert len(stations) == 1
        assert stations[0]["id"] == "3841"
        assert stations[0]["name"] == "Bengaluru Silk Board"
        assert "pm25" in stations[0]["parameters"]
        assert "pm10" in stations[0]["parameters"]


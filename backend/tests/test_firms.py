"""
Tests for FIRMS integration (services/firms.py) with mocked HTTP.
"""

import pytest
from datetime import datetime, timezone, timedelta
from io import StringIO
import pandas as pd
from unittest.mock import patch, MagicMock

from app.services.firms import get_fires, normalize_confidence, parse_firms_datetime
from app.services.mock_data import get_mock_fires
from app.config import settings
from app.schemas.observations import FetchResult, FireRecord, SourceMeta


class TestNormalizeConfidence:
    def test_viirs_low(self):
        conf, raw = normalize_confidence("l", "TEST")
        assert conf == "low"
        assert raw == "l"
    
    def test_viirs_nominal(self):
        conf, raw = normalize_confidence("n", "TEST")
        assert conf == "nominal"
    
    def test_viirs_high(self):
        conf, raw = normalize_confidence("h", "TEST")
        assert conf == "high"
    
    def test_modis_low(self):
        conf, raw = normalize_confidence("25", "TEST")
        assert conf == "low"
    
    def test_modis_nominal(self):
        conf, raw = normalize_confidence("50", "TEST")
        assert conf == "nominal"
    
    def test_modis_high(self):
        conf, raw = normalize_confidence("90", "TEST")
        assert conf == "high"
    
    def test_none_value(self):
        conf, raw = normalize_confidence(None, "TEST")
        assert conf == "nominal"
        assert raw is None


class TestParseFirmsDatetime:
    def test_valid_date_time(self):
        dt = parse_firms_datetime("2026-12-05", "0830")
        assert dt == datetime(2026, 12, 5, 8, 30, tzinfo=timezone.utc)
    
    def test_valid_date_time_int(self):
        dt = parse_firms_datetime("2026-12-05", 830)
        assert dt == datetime(2026, 12, 5, 8, 30, tzinfo=timezone.utc)
    
    def test_padded_time(self):
        dt = parse_firms_datetime("2026-12-05", "530")
        assert dt == datetime(2026, 12, 5, 5, 30, tzinfo=timezone.utc)
    
    def test_invalid_inputs(self):
        assert parse_firms_datetime("invalid", "0830") is None
        assert parse_firms_datetime("2026-12-05", "invalid") is None
        assert parse_firms_datetime(None, "0830") is None


class TestGetMockFires:
    def test_mock_fires_returns_records(self):
        result = get_mock_fires()
        assert isinstance(result, FetchResult)
        assert len(result.records) == 10
        assert result.meta.status == "mock"
        assert "SYNTHETIC" in " ".join(result.meta.warnings)
        
        for record in result.records:
            assert isinstance(record, FireRecord)
            assert record.source == "NASA_FIRMS_VIIRS_NOAA20_NRT_MOCK"
            assert record.latitude > 0
            assert record.longitude > 0
            assert record.confidence in ("low", "nominal", "high")


class TestGetFires:
    @patch("app.services.firms.settings")
    def test_get_fires_mock_mode(self, mock_settings):
        mock_settings.USE_MOCK_DATA = True
        mock_settings.FIRMS_MAP_KEY = ""
        mock_settings.FIRE_DELAY_THRESHOLD_HOURS = 3.0
        mock_settings.CACHE_TTL_FIRE_SEC = 600
        
        result = get_fires()
        assert result.meta.status == "mock"
        assert len(result.records) == 10

    @patch("app.services.firms.settings")
    @patch("app.services.firms.safe_http_get")
    def test_get_fires_no_api_key(self, mock_http, mock_settings):
        mock_settings.USE_MOCK_DATA = False
        mock_settings.FIRMS_MAP_KEY = ""
        mock_settings.FIRE_DELAY_THRESHOLD_HOURS = 3.0
        mock_settings.CACHE_TTL_FIRE_SEC = 600
        
        # Mock cache miss
        with patch("app.services.firms.get_cached_data", return_value=None):
            result = get_fires()
            assert result.meta.status == "unavailable"
            assert "FIRMS_MAP_KEY is missing" in result.meta.error

    @patch("app.services.firms.settings")
    @patch("app.services.firms.safe_http_get")
    def test_get_fires_success(self, mock_http, mock_settings):
        mock_settings.USE_MOCK_DATA = False
        mock_settings.FIRMS_MAP_KEY = "TEST_KEY"
        mock_settings.FIRE_DELAY_THRESHOLD_HOURS = 3.0
        mock_settings.CACHE_TTL_FIRE_SEC = 600
        
        # Use a fresh (now-anchored) timestamp so the test is deterministic
        # against the 3h delay threshold regardless of when the suite runs.
        now = datetime.now(timezone.utc)
        date_str = now.strftime("%Y-%m-%d")
        time_str = now.strftime("%H%M")
        csv_data = f"""latitude,longitude,acq_date,acq_time,frp,confidence,satellite,instrument,daynight
12.97,77.59,{date_str},{time_str},15.2,n,NOAA-20,VIIRS,D
13.01,77.62,{date_str},{time_str},22.5,h,NOAA-20,VIIRS,D"""
        
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.text = csv_data
        mock_http.return_value = (mock_resp, None)
        
        with patch("app.services.firms.get_cached_data", return_value=None):
            with patch("app.services.firms.set_cached_data") as mock_cache:
                result = get_fires(bbox=(77.0, 12.0, 78.0, 13.0), days=1)
                
        assert result.meta.status == "live"
        assert len(result.records) == 2
        assert result.records[0].confidence == "nominal"
        assert result.records[1].confidence == "high"
        mock_cache.assert_called_once()

    @patch("app.services.firms.settings")
    @patch("app.services.firms.safe_http_get")
    def test_get_fires_drops_invalid_coords(self, mock_http, mock_settings):
        mock_settings.USE_MOCK_DATA = False
        mock_settings.FIRMS_MAP_KEY = "TEST_KEY"
        mock_settings.FIRE_DELAY_THRESHOLD_HOURS = 3.0
        mock_settings.CACHE_TTL_FIRE_SEC = 600
        
        # CSV with invalid coordinates
        csv_data = """latitude,longitude,acq_date,acq_time,frp,confidence,satellite,instrument,daynight
12.97,77.59,2026-12-05,0830,15.2,n,NOAA-20,VIIRS,D
999.0,77.59,2026-12-05,0900,22.5,h,NOAA-20,VIIRS,D
12.97,999.0,2026-12-05,0915,10.0,l,NOAA-20,VIIRS,D"""
        
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.text = csv_data
        mock_http.return_value = (mock_resp, None)
        
        with patch("app.services.firms.get_cached_data", return_value=None):
            with patch("app.services.firms.set_cached_data"):
                result = get_fires(bbox=(77.0, 12.0, 78.0, 13.0), days=1)
                
        assert len(result.records) == 1
        assert result.meta.dropped_count == 2

    @patch("app.services.firms.settings")
    @patch("app.services.firms.safe_http_get")
    def test_get_fires_api_error_fallback_cache(self, mock_http, mock_settings):
        mock_settings.USE_MOCK_DATA = False
        mock_settings.FIRMS_MAP_KEY = "TEST_KEY"
        mock_settings.FIRE_DELAY_THRESHOLD_HOURS = 3.0
        mock_settings.CACHE_TTL_FIRE_SEC = 600
        
        mock_http.return_value = (None, "Connection timeout")
        
        # Provide valid cached data
        cached = {
            "records": [{
                "source": "NASA_FIRMS_VIIRS_NOAA20_NRT",
                "latitude": 12.97,
                "longitude": 77.59,
                "observation_time": "2026-12-05T08:30:00Z",
                "frp": 15.2,
                "confidence": "nominal",
                "confidence_raw": 65,
                "satellite": "NOAA-20",
                "instrument": "VIIRS",
                "daynight": "D",
                "raw": {}
            }],
            "meta": {
                "source": "NASA_FIRMS",
                "fetched_at": datetime.now(timezone.utc).isoformat(),
                "status": "live",
                "newest_observation_time": "2026-12-05T08:30:00Z",
                "age_minutes": 30.0,
                "record_count": 1,
                "dropped_count": 0,
                "warnings": [],
                "error": None,
                "message": "Cached data"
            }
        }
        
        with patch("app.services.firms.get_cached_data", return_value=cached):
            result = get_fires()
            assert result.meta.status == "cached"
            assert len(result.records) == 1
            assert any("cached" in w.lower() for w in result.meta.warnings)

    @patch("app.services.firms.settings")
    @patch("app.services.firms.safe_http_get")
    def test_get_fires_multiple_sources(self, mock_http, mock_settings):
        mock_settings.USE_MOCK_DATA = False
        mock_settings.FIRMS_MAP_KEY = "TEST_KEY"
        mock_settings.FIRE_DELAY_THRESHOLD_HOURS = 3.0
        mock_settings.CACHE_TTL_FIRE_SEC = 600
        
        csv_data = "latitude,longitude,acq_date,acq_time,frp,confidence,satellite,instrument,daynight\n12.97,77.59,2026-12-05,0830,15.2,n,NOAA-20,VIIRS,D"
        
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.text = csv_data
        mock_http.return_value = (mock_resp, None)
        
        with patch("app.services.firms.get_cached_data", return_value=None):
            with patch("app.services.firms.set_cached_data"):
                result = get_fires(source=["VIIRS_NOAA20_NRT", "VIIRS_SNPP_NRT"])
                
        assert mock_http.call_count == 2
        assert len(result.records) == 2  # 1 per source

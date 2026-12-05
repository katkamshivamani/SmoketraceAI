"""
Tests for FastAPI routes (routes/data.py) with mocked services.
"""

import pytest
from datetime import datetime, timezone
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock

from app.main import app
from app.schemas.observations import (
    FetchResult, FireRecord, AirQualityRecord, WeatherRecord, 
    SourceMeta, DataSnapshot
)


client = TestClient(app)


def mock_fetch_result(record_class, count=1, status="live"):
    """Helper to create a mock FetchResult with records."""
    now = datetime.now(timezone.utc)
    records = []
    for i in range(count):
        if record_class == FireRecord:
            records.append(FireRecord(
                source="TEST", latitude=12.97, longitude=77.59,
                observation_time=now, frp=15.0, confidence="nominal"
            ))
        elif record_class == AirQualityRecord:
            records.append(AirQualityRecord(
                source="TEST", station_id=f"S{i}", station_name=f"Station {i}",
                latitude=12.97, longitude=77.59, parameter="pm25",
                value=45.0, unit="ug/m3", observation_time=now, fetched_at=now
            ))
        elif record_class == WeatherRecord:
            records.append(WeatherRecord(
                source="TEST", latitude=12.97, longitude=77.59,
                wind_speed_10m=12.0, wind_direction_10m=240.0, wind_toward_deg=60.0,
                observation_time=now, fetched_at=now
            ))
    
    return FetchResult(
        records=records,
        meta=SourceMeta(source="TEST", fetched_at=now, status=status, record_count=count)
    )


class TestHealthEndpoint:
    def test_health_check(self):
        response = client.get("/api/data/health")
        assert response.status_code == 200
        data = response.json()
        assert "firms_configured" in data
        assert "openaq_configured" in data
        assert "use_mock_data" in data


class TestFiresEndpoint:
    @patch("app.routes.data.get_fires")
    def test_get_fires_success(self, mock_get_fires):
        mock_get_fires.return_value = mock_fetch_result(FireRecord, count=2)
        
        response = client.get("/api/data/fires?bbox=77.0,12.0,78.0,13.0&days=1")
        
        assert response.status_code == 200
        data = response.json()
        assert data["meta"]["status"] == "live"
        assert len(data["records"]) == 2
        assert data["records"][0]["source"] == "TEST"

    @patch("app.routes.data.get_fires")
    def test_get_fires_invalid_bbox(self, mock_get_fires):
        response = client.get("/api/data/fires?bbox=invalid")
        
        assert response.status_code == 400
        assert "Invalid bbox" in response.json()["detail"]


class TestAirQualityEndpoint:
    @patch("app.routes.data.get_air_quality")
    def test_get_aq_success(self, mock_get_aq):
        mock_get_aq.return_value = mock_fetch_result(AirQualityRecord, count=1)
        
        response = client.get("/api/data/air-quality?bbox=77.0,12.0,78.0,13.0&parameter=pm25")
        
        assert response.status_code == 200
        data = response.json()
        assert data["meta"]["status"] == "live"
        assert len(data["records"]) == 1
        assert data["records"][0]["parameter"] == "pm25"


class TestStationsEndpoint:
    @patch("app.routes.data.list_stations")
    def test_get_stations(self, mock_list_stations):
        mock_list_stations.return_value = [
            {"id": "S1", "name": "Station 1", "latitude": 12.97, "longitude": 77.59, "parameters": ["pm25"]}
        ]
        
        response = client.get("/api/data/stations?bbox=77.0,12.0,78.0,13.0")
        
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) == 1
        assert data[0]["id"] == "S1"


class TestWeatherEndpoint:
    @patch("app.routes.data.get_weather")
    def test_get_weather_get(self, mock_get_weather):
        mock_get_weather.return_value = mock_fetch_result(WeatherRecord, count=1)
        
        response = client.get("/api/data/weather?lat=12.97&lon=77.59")
        
        assert response.status_code == 200
        data = response.json()
        assert data["meta"]["status"] == "live"
        assert len(data["records"]) == 1

    @patch("app.routes.data.get_weather")
    def test_get_weather_post(self, mock_get_weather):
        mock_get_weather.return_value = mock_fetch_result(WeatherRecord, count=2)
        
        response = client.post(
            "/api/data/weather",
            json={"points": [{"lat": 12.97, "lon": 77.59}, {"lat": 13.0, "lon": 77.6}]}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data["records"]) == 2

    def test_get_weather_post_invalid(self):
        response = client.post("/api/data/weather", json={"points": []})
        assert response.status_code == 400


class TestSnapshotEndpoint:
    @patch("app.routes.data.get_snapshot")
    def test_get_snapshot(self, mock_get_snapshot):
        now = datetime.now(timezone.utc)
        mock_get_snapshot.return_value = DataSnapshot(
            bbox=[68.0, 6.0, 98.0, 36.0],
            fires=mock_fetch_result(FireRecord, count=1),
            air_quality=mock_fetch_result(AirQualityRecord, count=1),
            weather=mock_fetch_result(WeatherRecord, count=1),
            generated_at=now,
        )
        
        response = client.get("/api/data/snapshot?bbox=77.0,12.0,78.0,13.0&days=1")
        
        assert response.status_code == 200
        data = response.json()
        assert "fires" in data
        assert "air_quality" in data
        assert "weather" in data
        assert "bbox" in data
        assert "generated_at" in data


class TestFreshnessEndpoint:
    @patch("app.routes.data.get_fires")
    @patch("app.routes.data.get_air_quality")
    @patch("app.routes.data.get_weather")
    def test_get_freshness(self, mock_weather, mock_aq, mock_fires):
        now = datetime.now(timezone.utc)
        mock_fires.return_value = mock_fetch_result(FireRecord, status="live")
        mock_aq.return_value = mock_fetch_result(AirQualityRecord, status="live")
        mock_weather.return_value = mock_fetch_result(WeatherRecord, status="live")
        
        response = client.get("/api/data/freshness")
        
        assert response.status_code == 200
        data = response.json()
        assert "fires" in data
        assert "air_quality" in data
        assert "weather" in data
        for source_meta in data.values():
            assert "status" in source_meta
            assert "fetched_at" in source_meta


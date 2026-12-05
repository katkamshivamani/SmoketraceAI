"""
Tests for Pydantic schemas in schemas/observations.py
"""

import pytest
from datetime import datetime, timezone
import pandas as pd

from app.schemas.observations import (
    FireRecord,
    AirQualityRecord,
    WeatherRecord,
    SourceMeta,
    FetchResult,
    DataSnapshot,
    StatusType,
)


class TestFireRecord:
    def test_fire_record_creation(self, sample_fire_record):
        record = FireRecord(**sample_fire_record)
        assert record.source == "NASA_FIRMS_VIIRS_NOAA20_NRT"
        assert record.latitude == 12.9716
        assert record.longitude == 77.5946
        assert record.confidence == "nominal"
        assert record.confidence_raw == 65
        assert record.observation_time.tzinfo == timezone.utc

    def test_fire_record_invalid_latitude(self, sample_fire_record):
        sample_fire_record["latitude"] = 95.0
        with pytest.raises(ValueError):
            FireRecord(**sample_fire_record)

    def test_fire_record_invalid_longitude(self, sample_fire_record):
        sample_fire_record["longitude"] = 200.0
        with pytest.raises(ValueError):
            FireRecord(**sample_fire_record)

    def test_fire_record_observation_time_parsing(self):
        # Test ISO string with Z
        record = FireRecord(
            source="TEST",
            latitude=10.0,
            longitude=20.0,
            observation_time="2026-12-05T08:30:00Z",
        )
        assert record.observation_time == datetime(2026, 12, 5, 8, 30, tzinfo=timezone.utc)

        # Test naive datetime (should get UTC)
        record2 = FireRecord(
            source="TEST",
            latitude=10.0,
            longitude=20.0,
            observation_time=datetime(2026, 12, 5, 8, 30),
        )
        assert record2.observation_time.tzinfo == timezone.utc


class TestAirQualityRecord:
    def test_aq_record_creation(self, sample_aq_record):
        record = AirQualityRecord(**sample_aq_record)
        assert record.station_id == "openaq-test-001"
        assert record.parameter == "pm25"
        assert record.value == 45.5
        assert record.unit == "ug/m3"
        assert record.observation_time.tzinfo == timezone.utc
        assert record.fetched_at.tzinfo == timezone.utc

    def test_aq_record_invalid_parameter(self, sample_aq_record):
        # Should accept any parameter string (not validated to specific values)
        sample_aq_record["parameter"] = "o3"
        record = AirQualityRecord(**sample_aq_record)
        assert record.parameter == "o3"


class TestWeatherRecord:
    def test_weather_record_creation(self, sample_weather_record):
        record = WeatherRecord(**sample_weather_record)
        assert record.wind_speed_10m == 12.5
        assert record.wind_direction_10m == 240.0
        assert record.wind_toward_deg == 60.0
        assert record.temperature_2m == 28.4
        assert record.observation_time.tzinfo == timezone.utc

    def test_weather_record_wind_direction_validation(self, sample_weather_record):
        sample_weather_record["wind_direction_10m"] = 400.0
        with pytest.raises(ValueError):
            WeatherRecord(**sample_weather_record)

    def test_weather_record_wind_toward_validation(self, sample_weather_record):
        sample_weather_record["wind_toward_deg"] = -10.0
        with pytest.raises(ValueError):
            WeatherRecord(**sample_weather_record)


class TestSourceMeta:
    def test_source_meta_creation(self):
        meta = SourceMeta(
            source="TestSource",
            fetched_at=datetime.now(timezone.utc),
            status="live",
            record_count=10,
            dropped_count=1,
            warnings=["Test warning"],
        )
        assert meta.source == "TestSource"
        assert meta.status == "live"
        assert meta.record_count == 10

    def test_source_meta_status_validation(self):
        with pytest.raises(ValueError):
            SourceMeta(
                source="Test",
                fetched_at=datetime.now(timezone.utc),
                status="invalid_status",  # Should fail
            )

    def test_source_meta_fetched_at_parsing(self):
        meta = SourceMeta(
            source="Test",
            fetched_at="2026-12-05T09:00:00Z",
            status="live",
        )
        assert meta.fetched_at.tzinfo == timezone.utc


class TestFetchResult:
    def test_fetch_result_to_dataframe(self, sample_fire_record):
        record = FireRecord(**sample_fire_record)
        result = FetchResult[FireRecord](records=[record], meta=SourceMeta(
            source="Test", fetched_at=datetime.now(timezone.utc), status="live"
        ))
        df = result.to_dataframe()
        assert len(df) == 1
        assert "observation_time" in df.columns
        assert df["observation_time"].dt.tz is not None  # tz-aware

    def test_fetch_result_empty_dataframe(self):
        result = FetchResult[FireRecord](records=[], meta=SourceMeta(
            source="Test", fetched_at=datetime.now(timezone.utc), status="live"
        ))
        df = result.to_dataframe()
        assert len(df) == 0
        assert isinstance(df, pd.DataFrame)


class TestDataSnapshot:
    def test_snapshot_creation(self):
        snapshot = DataSnapshot(
            bbox=[68.0, 6.0, 98.0, 36.0],
            fires=FetchResult[FireRecord](records=[], meta=SourceMeta(
                source="Test", fetched_at=datetime.now(timezone.utc), status="live"
            )),
            air_quality=FetchResult[AirQualityRecord](records=[], meta=SourceMeta(
                source="Test", fetched_at=datetime.now(timezone.utc), status="live"
            )),
            weather=FetchResult[WeatherRecord](records=[], meta=SourceMeta(
                source="Test", fetched_at=datetime.now(timezone.utc), status="live"
            )),
            generated_at=datetime.now(timezone.utc),
        )
        assert snapshot.bbox == [68.0, 6.0, 98.0, 36.0]
        assert snapshot.generated_at.tzinfo == timezone.utc

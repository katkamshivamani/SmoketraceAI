"""
Tests for ingestion orchestration (services/ingestion.py) with mocked services.
"""

import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch, MagicMock
import pandas as pd

from app.services.ingestion import (
    get_snapshot,
    get_snapshot_with_extra_weather,
    fires_df,
    air_quality_df,
    weather_df,
    stations_df,
)
from app.schemas.observations import (
    DataSnapshot,
    FetchResult,
    FireRecord,
    AirQualityRecord,
    WeatherRecord,
    SourceMeta,
)


class TestFiresDf:
    @patch("app.services.ingestion.get_fires")
    def test_fires_df_returns_dataframe(self, mock_get_fires):
        mock_get_fires.return_value = FetchResult[FireRecord](
            records=[
                FireRecord(
                    source="TEST", latitude=12.97, longitude=77.59,
                    observation_time=datetime.now(timezone.utc),
                    frp=15.0, confidence="nominal"
                )
            ],
            meta=SourceMeta(source="TEST", fetched_at=datetime.now(timezone.utc), status="live", record_count=1)
        )
        
        df = fires_df()
        
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 1
        assert "frp" in df.columns
        assert "observation_time" in df.columns
        assert df["observation_time"].dt.tz is not None


class TestAirQualityDf:
    @patch("app.services.ingestion.get_air_quality")
    def test_aq_df_returns_dataframe(self, mock_get_aq):
        mock_get_aq.return_value = FetchResult[AirQualityRecord](
            records=[
                AirQualityRecord(
                    source="TEST", station_id="S1", station_name="Station 1",
                    latitude=12.97, longitude=77.59,
                    parameter="pm25", value=45.0, unit="ug/m3",
                    observation_time=datetime.now(timezone.utc),
                    fetched_at=datetime.now(timezone.utc),
                )
            ],
            meta=SourceMeta(source="TEST", fetched_at=datetime.now(timezone.utc), status="live", record_count=1)
        )
        
        df = air_quality_df()
        
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 1
        assert "value" in df.columns
        assert "parameter" in df.columns


class TestWeatherDf:
    @patch("app.services.ingestion.get_weather")
    def test_weather_df_returns_dataframe(self, mock_get_weather):
        mock_get_weather.return_value = FetchResult[WeatherRecord](
            records=[
                WeatherRecord(
                    source="TEST", latitude=12.97, longitude=77.59,
                    wind_speed_10m=12.0, wind_direction_10m=240.0, wind_toward_deg=60.0,
                    observation_time=datetime.now(timezone.utc),
                    fetched_at=datetime.now(timezone.utc),
                )
            ],
            meta=SourceMeta(source="TEST", fetched_at=datetime.now(timezone.utc), status="live", record_count=1)
        )
        
        df = weather_df(points=[(12.97, 77.59)])
        
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 1
        assert "wind_speed_10m" in df.columns
        assert "wind_toward_deg" in df.columns


class TestGetSnapshot:
    @patch("app.services.ingestion.get_fires")
    @patch("app.services.ingestion.get_air_quality")
    @patch("app.services.ingestion.get_weather")
    def test_snapshot_parallel_fetch(self, mock_weather, mock_aq, mock_fires):
        mock_fires.return_value = FetchResult[FireRecord](
            records=[FireRecord(source="TEST", latitude=13.3, longitude=77.5, observation_time=datetime.now(timezone.utc), frp=15.0)],
            meta=SourceMeta(source="TEST", fetched_at=datetime.now(timezone.utc), status="live", record_count=1)
        )
        mock_aq.return_value = FetchResult[AirQualityRecord](
            records=[AirQualityRecord(source="TEST", station_id="S1", latitude=12.92, longitude=77.62, parameter="pm25", value=45.0, unit="ug/m3", observation_time=datetime.now(timezone.utc), fetched_at=datetime.now(timezone.utc))],
            meta=SourceMeta(source="TEST", fetched_at=datetime.now(timezone.utc), status="live", record_count=1)
        )
        mock_weather.return_value = FetchResult[WeatherRecord](
            records=[WeatherRecord(source="TEST", latitude=12.92, longitude=77.62, wind_speed_10m=12.0, wind_direction_10m=240.0, wind_toward_deg=60.0, observation_time=datetime.now(timezone.utc), fetched_at=datetime.now(timezone.utc))],
            meta=SourceMeta(source="TEST", fetched_at=datetime.now(timezone.utc), status="live", record_count=1)
        )
        
        snapshot = get_snapshot()
        
        assert isinstance(snapshot, DataSnapshot)
        assert len(snapshot.fires.records) == 1
        assert len(snapshot.air_quality.records) == 1
        assert len(snapshot.weather.records) == 1
        assert snapshot.bbox == [68.0, 6.0, 98.0, 36.0]
        
        # Verify weather was called for AQ station + fire centroid
        # The fire centroid is (13.3, 77.5) and AQ station is (12.92, 77.62)
        mock_weather.assert_called_once()
        called_points = mock_weather.call_args[0][0]
        assert (12.92, 77.62) in called_points  # AQ station
        assert (13.3, 77.5) in called_points  # Fire centroid

    @patch("app.services.ingestion.get_fires")
    @patch("app.services.ingestion.get_air_quality")
    @patch("app.services.ingestion.get_weather")
    def test_snapshot_no_stations_no_fires(self, mock_weather, mock_aq, mock_fires):
        mock_fires.return_value = FetchResult[FireRecord](records=[], meta=SourceMeta(source="TEST", fetched_at=datetime.now(timezone.utc), status="live", record_count=0))
        mock_aq.return_value = FetchResult[AirQualityRecord](records=[], meta=SourceMeta(source="TEST", fetched_at=datetime.now(timezone.utc), status="live", record_count=0))
        mock_weather.return_value = FetchResult[WeatherRecord](
            records=[WeatherRecord(source="TEST", latitude=83.0, longitude=21.0, wind_speed_10m=12.0, wind_direction_10m=240.0, wind_toward_deg=60.0, observation_time=datetime.now(timezone.utc), fetched_at=datetime.now(timezone.utc))],
            meta=SourceMeta(source="TEST", fetched_at=datetime.now(timezone.utc), status="live", record_count=1)
        )
        
        # Default bbox center = (83.0, 21.0)
        snapshot = get_snapshot()
        
        assert len(snapshot.fires.records) == 0
        assert len(snapshot.air_quality.records) == 0
        assert len(snapshot.weather.records) == 1
        # Weather called for bbox center
        called_points = mock_weather.call_args[0][0]
        assert (83.0, 21.0) in called_points


class TestGetSnapshotWithExtraWeather:
    @patch("app.services.ingestion.get_fires")
    @patch("app.services.ingestion.get_air_quality")
    @patch("app.services.ingestion.get_weather")
    def test_snapshot_extra_weather_points(self, mock_weather, mock_aq, mock_fires):
        mock_fires.return_value = FetchResult[FireRecord](records=[], meta=SourceMeta(source="TEST", fetched_at=datetime.now(timezone.utc), status="live", record_count=0))
        mock_aq.return_value = FetchResult[AirQualityRecord](records=[], meta=SourceMeta(source="TEST", fetched_at=datetime.now(timezone.utc), status="live", record_count=0))
        mock_weather.return_value = FetchResult[WeatherRecord](
            records=[
                WeatherRecord(source="TEST", latitude=12.97, longitude=77.59, wind_speed_10m=12.0, wind_direction_10m=240.0, wind_toward_deg=60.0, observation_time=datetime.now(timezone.utc), fetched_at=datetime.now(timezone.utc)),
                WeatherRecord(source="TEST", latitude=13.0, longitude=77.6, wind_speed_10m=10.0, wind_direction_10m=220.0, wind_toward_deg=40.0, observation_time=datetime.now(timezone.utc), fetched_at=datetime.now(timezone.utc)),
            ],
            meta=SourceMeta(source="TEST", fetched_at=datetime.now(timezone.utc), status="live", record_count=2)
        )
        
        extra_points = [(13.0, 77.6), (13.1, 77.7)]
        snapshot = get_snapshot_with_extra_weather(extra_weather_points=extra_points)
        
        assert len(snapshot.weather.records) == 2
        called_points = mock_weather.call_args[0][0]
        assert (13.0, 77.6) in called_points
        assert (13.1, 77.7) in called_points


class TestStationsDf:
    @patch("app.services.ingestion.list_stations")
    def test_stations_df(self, mock_list):
        mock_list.return_value = [
            {"id": "S1", "name": "Station 1", "latitude": 12.97, "longitude": 77.59, "parameters": ["pm25"], "provider": "OpenAQ"},
        ]
        
        df = stations_df()
        
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 1
        assert "id" in df.columns
        assert "name" in df.columns


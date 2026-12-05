"""
Tests for common utilities in services/common.py
"""

import pytest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch, MagicMock

from app.services.common import (
    parse_utc_datetime,
    is_valid_coordinate,
    build_source_meta,
)
from app.schemas.observations import StatusType


class TestParseUtcDatetime:
    def test_parse_iso_string_z(self):
        dt = parse_utc_datetime("2026-12-05T08:30:00Z")
        assert dt == datetime(2026, 12, 5, 8, 30, tzinfo=timezone.utc)

    def test_parse_iso_string_offset(self):
        dt = parse_utc_datetime("2026-12-05T08:30:00+00:00")
        assert dt == datetime(2026, 12, 5, 8, 30, tzinfo=timezone.utc)

    def test_parse_iso_string_with_timezone(self):
        dt = parse_utc_datetime("2026-12-05T03:30:00-05:00")
        assert dt == datetime(2026, 12, 5, 8, 30, tzinfo=timezone.utc)

    def test_parse_datetime_object(self):
        dt = datetime(2026, 12, 5, 8, 30, tzinfo=timezone.utc)
        parsed = parse_utc_datetime(dt)
        assert parsed == dt

    def test_parse_naive_datetime(self):
        dt = datetime(2026, 12, 5, 8, 30)
        parsed = parse_utc_datetime(dt)
        assert parsed == datetime(2026, 12, 5, 8, 30, tzinfo=timezone.utc)

    def test_parse_epoch_timestamp(self):
        # Unix timestamp for 2026-12-05T08:30:00Z
        ts = 1796459400
        dt = parse_utc_datetime(ts)
        assert dt == datetime(2026, 12, 5, 8, 30, tzinfo=timezone.utc)

    def test_parse_none(self):
        assert parse_utc_datetime(None) is None

    def test_parse_invalid_string(self):
        assert parse_utc_datetime("not-a-date") is None

    def test_parse_empty_string(self):
        assert parse_utc_datetime("") is None


class TestIsValidCoordinate:
    def test_valid_coordinates(self):
        assert is_valid_coordinate(12.97, 77.59) is True
        assert is_valid_coordinate(-90, -180) is True
        assert is_valid_coordinate(90, 180) is True
        assert is_valid_coordinate(0, 0) is True

    def test_invalid_latitude(self):
        assert is_valid_coordinate(91, 0) is False
        assert is_valid_coordinate(-91, 0) is False

    def test_invalid_longitude(self):
        assert is_valid_coordinate(0, 181) is False
        assert is_valid_coordinate(0, -181) is False

    def test_nan_inf(self):
        assert is_valid_coordinate(float('nan'), 0) is False
        assert is_valid_coordinate(0, float('inf')) is False

    def test_string_coordinates(self):
        assert is_valid_coordinate("12.97", "77.59") is True
        assert is_valid_coordinate("invalid", "0") is False


class TestBuildSourceMeta:
    def test_build_live_meta(self):
        fetched = datetime.now(timezone.utc)
        obs_times = [fetched - timedelta(minutes=30)]
        
        meta = build_source_meta(
            source="TestAPI",
            fetched_at=fetched,
            status="live",
            observation_times=obs_times,
            delay_threshold_hours=1.0,
        )
        
        assert meta.source == "TestAPI"
        assert meta.status == "live"
        assert meta.record_count == 1
        assert meta.newest_observation_time == obs_times[0]
        assert meta.age_minutes is not None
        assert meta.age_minutes == pytest.approx(30, rel=0.1)

    def test_build_delayed_meta(self):
        fetched = datetime.now(timezone.utc)
        obs_times = [fetched - timedelta(hours=4)]
        
        meta = build_source_meta(
            source="TestAPI",
            fetched_at=fetched,
            status="live",
            observation_times=obs_times,
            delay_threshold_hours=1.0,
        )
        
        # Should be upgraded to "delayed"
        assert meta.status == "delayed"
        assert any("delayed" in w.lower() for w in meta.warnings)

    def test_build_meta_with_error(self):
        fetched = datetime.now(timezone.utc)
        
        meta = build_source_meta(
            source="TestAPI",
            fetched_at=fetched,
            status="unavailable",
            observation_times=[],
            error="Connection timeout",
        )
        
        assert meta.status == "unavailable"
        assert meta.error == "Connection timeout"
        assert meta.record_count == 0

    def test_build_meta_dropped_count(self):
        fetched = datetime.now(timezone.utc)
        
        meta = build_source_meta(
            source="TestAPI",
            fetched_at=fetched,
            status="live",
            observation_times=[fetched],
            dropped_count=5,
        )
        
        assert meta.dropped_count == 5

"""Live-mode integration tests with realistic Person 1 / Person 2 mocks.

These tests simulate what teammates' modules will actually return:
alternate field names, wrapped dicts, DataFrames, timezone offsets,
naive datetimes, numpy values, NaN/Infinity, sync AND async functions.

No network access.
"""
from __future__ import annotations

import math
import time
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from app.core.cache import TTLCache, set_cache
from app.core.pipeline import run_analysis
from app.integration.normalize import (
    _json_safe, _parse_time, _to_float, normalize_fires, normalize_air_quality,
    normalize_weather, normalize_clusters, normalize_anomalies,
)
from app.integration.registry import Registry, set_registry, get_registry
from app.schemas import DataMode, PriorityLevel
from app.config import get_settings


def _iso(minutes_ago: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).isoformat().replace("+00:00", "Z")


# --- Realistic upstream payloads ---

def realistic_fires(bbox=None, days=1):
    """FIRMS-style records: alt keys, numeric strings, naive UTC datetimes."""
    now = datetime.now(timezone.utc)
    rows = []
    for i in range(8):
        rows.append({
            "source": "NASA_FIRMS",
            "lat": "29.00",                       # string latitude
            "lon": 77.00 + (i % 3) * 0.01,        # float longitude
            "acq_datetime": (now - timedelta(minutes=10 + i * 15)).strftime("%Y-%m-%d %H:%M:%S"),  # naive UTC
            "frp": "12.4",                         # numeric string
            "confidence": "h",                     # short code
            "brightness": 330.1,
        })
    return {"data": rows}  # wrapped dict


def realistic_aq(bbox=None):
    """OpenAQ-style: nested coordinates, uppercase parameter, offset timestamp."""
    obs = datetime.now(timezone.utc) - timedelta(minutes=20)
    ist = obs.astimezone(timezone(timedelta(hours=5, minutes=30)))
    return {
        "results": [
            {
                "station_id": 4242,
                "station_name": "Delhi ITO",
                "coordinates": {"latitude": 28.7, "longitude": 77.2},
                "parameter": "PM2.5",
                "value": 185.0,
                "unit": "µg/m³",
                "datetime": ist.isoformat(),  # +05:30 offset
            },
            {
                "station_id": "DELHI_002",
                "coordinates": {"latitude": 29.3, "longitude": 76.9},
                "parameter": "pm25",
                "value": 42,
                "unit": "ug/m3",
                "datetime": _iso(25),
            },
        ]
    }


def realistic_weather(lat, lon):
    """Open-Meteo style: values nested under 'current'."""
    return {
        "latitude": lat,
        "longitude": lon,
        "current": {
            "wind_speed_10m": 14.0,
            "wind_direction_10m": 340,
            "time": _iso(10),
        },
    }


def realistic_clusters(detections):
    """DBSCAN-style DataFrame with alternative column names."""
    return pd.DataFrame([{
        "label": "c1",
        "lat": 29.0,
        "lon": 77.0,
        "size": len(detections),
        "frp_sum": 99.2,
        "start_time": _iso(130),
        "end_time": _iso(10),
        "points": detections,
    }])


def realistic_anomalies(readings):
    """IsolationForest-style: sklearn labels + negative score_samples."""
    return {
        "anomalies": [
            {
                "station": "4242",
                "param": "PM2.5",
                "value": 185.0,
                "timestamp": _iso(20),
                "flag": -1,
                "score": -1.5,
                "algorithm": "isolation_forest",
            },
            {
                "station": "DELHI_002",
                "param": "pm25",
                "value": 42,
                "timestamp": _iso(25),
                "flag": 1,
                "score": -0.1,
            },
        ]
    }


@pytest.fixture(autouse=True)
def clean_globals():
    set_registry(Registry())
    set_cache(TTLCache(default_ttl=300))
    yield
    set_registry(Registry())
    set_cache(TTLCache(default_ttl=300))


def _install_live_registry(fires_fn, aq_fn, weather_fn, cluster_fn, anomaly_fn):
    registry = get_registry()
    registry._functions.update({
        "fires": fires_fn,
        "air_quality": aq_fn,
        "weather": weather_fn,
        "fire_clustering": cluster_fn,
        "anomaly_detection": anomaly_fn,
    })
    registry._sources.update({
        "fires": "person1",
        "air_quality": "person1",
        "weather": "person1",
        "fire_clustering": "person2",
        "anomaly_detection": "person2",
    })
    registry._loaded = True
    return registry


class TestLivePipeline:
    """Live mode end-to-end with realistic upstream shapes."""

    def test_live_pipeline_uses_all_upstream_modules(self):
        _install_live_registry(
            realistic_fires, realistic_aq, realistic_weather,
            realistic_clusters, realistic_anomalies,
        )

        result = run_analysis(mode="live", bbox="68,6,98,36", days=1)

        assert result.meta.data_mode == DataMode.LIVE
        assert result.meta.integration.fires == "person1"
        assert result.meta.integration.air_quality == "person1"
        assert result.meta.integration.weather == "person1"
        assert result.meta.integration.fire_clustering == "person2"
        assert result.meta.integration.anomaly_detection == "person2"

        # Live data actually used
        assert len(result.fires) == 8
        assert len(result.clusters) == 1
        assert len(result.incidents) == 1

        inc = result.incidents[0]
        assert inc.priority == PriorityLevel.HIGH
        assert inc.causation_confirmed is False
        assert inc.wind_alignment.value == "potentially_aligned"
        assert inc.station is not None
        assert inc.station.is_anomaly is True
        # sklearn negative score converted to 0-1
        assert inc.station.anomaly_score is not None
        assert 0.0 <= inc.station.anomaly_score <= 1.0
        # No demo fallback warnings
        assert not any("fallback" in w.lower() and "demo" in w.lower()
                       for w in result.meta.warnings)
        # Freshness is live, not demo
        assert result.meta.sources["fire"].status.value == "live"

    def test_live_pipeline_supports_async_person1(self):
        async def async_fires(bbox, days):
            return realistic_fires()

        async def async_aq(bbox):
            return realistic_aq()

        async def async_weather(lat, lon):
            return realistic_weather(lat, lon)

        _install_live_registry(
            async_fires, async_aq, async_weather,
            realistic_clusters, realistic_anomalies,
        )

        result = run_analysis(mode="live", bbox="68,6,98,36", days=1)

        assert result.meta.data_mode == DataMode.LIVE
        assert result.meta.integration.fires == "person1"
        assert len(result.fires) == 8
        assert len(result.incidents) == 1
        assert result.incidents[0].station is not None

    def test_live_mode_upstream_failure_is_graceful(self):
        def boom(*args, **kwargs):
            raise RuntimeError("upstream exploded")

        _install_live_registry(boom, boom, boom, boom, boom)

        result = run_analysis(mode="live", bbox="68,6,98,36", days=1)

        # Fallback clustering/anomalies are ours, so no 500 and no demo data
        assert result.meta.data_mode == DataMode.LIVE
        assert result.incidents == []
        assert any("failed" in w.lower() for w in result.meta.warnings)
        assert not any(f.source == "DEMO_SYNTHETIC" for f in result.fires)

    def test_live_mode_empty_results_are_reported(self):
        _install_live_registry(
            lambda bbox, days: [],
            lambda bbox: [],
            lambda lat, lon: None,
            lambda detections: [],
            realistic_anomalies,
        )

        result = run_analysis(mode="live", bbox="68,6,98,36", days=1)

        assert result.meta.data_mode == DataMode.LIVE
        assert result.incidents == []
        joined = " ".join(result.meta.warnings).lower()
        assert "no usable fire detections" in joined
        assert "no usable air-quality" in joined

    def test_auto_mode_partial_data_falls_back_to_demo(self):
        _install_live_registry(
            realistic_fires,
            lambda bbox: [],       # no stations -> auto must fall back
            realistic_weather,
            realistic_clusters, realistic_anomalies,
        )

        result = run_analysis(mode="auto", bbox="68,6,98,36", days=1)

        assert result.meta.data_mode == DataMode.DEMO_FALLBACK
        assert any("demo fallback" in w.lower() for w in result.meta.warnings)


class TestNormalizationHardening:
    """Real-world data quirks must never crash or leak invalid JSON."""

    def test_nan_and_inf_are_dropped(self):
        assert _to_float(float("nan")) is None
        assert _to_float(float("inf")) is None
        assert _to_float("-inf") is None
        assert _to_float("12.4") == 12.4
        assert _to_float({"value": 5}) == 5

    def test_json_safe_handles_numpy_and_timestamps(self):
        raw = {
            "np_float": np.float32(1.5),
            "np_int": np.int64(3),
            "ts": pd.Timestamp("2026-12-05T08:30:00Z"),
            "nat": pd.NaT,
            "nan": float("nan"),
            "nested": [np.float64(2.0), {"x": np.int32(1)}],
        }
        safe = _json_safe(raw)
        import json
        json.dumps(safe, allow_nan=False)  # must not raise
        assert safe["np_float"] == 1.5
        assert safe["np_int"] == 3
        assert safe["ts"].endswith("Z")
        assert safe["nat"] is None
        assert safe["nan"] is None

    def test_naive_datetime_treated_as_utc(self):
        assert _parse_time("2026-12-05 08:30:00") == "2026-12-05T08:30:00Z"

    def test_offset_datetime_converted_to_utc(self):
        # 08:30 at +05:30 == 03:00 UTC
        assert _parse_time("2026-12-05T08:30:00+05:30") == "2026-12-05T03:00:00Z"

    def test_epoch_milliseconds_parsed(self):
        parsed = _parse_time(1764920000000)
        assert parsed is not None and parsed.endswith("Z")

    def test_fire_nan_frp_kept_with_none(self):
        fires, warnings = normalize_fires([{
            "lat": 29.0, "lon": 77.0,
            "time": "2026-12-05T08:00:00Z",
            "frp": float("nan"),
        }])
        assert len(fires) == 1
        assert fires[0].frp is None
        assert not any("nan" in w.lower() for w in warnings)

    def test_aq_nan_value_dropped(self):
        aq, warnings = normalize_air_quality([{
            "station_id": "S1", "lat": 29.0, "lon": 77.0,
            "parameter": "pm25", "value": float("nan"),
            "observation_time": "2026-12-05T08:00:00Z",
        }])
        assert aq == []
        assert any("invalid value" in w.lower() for w in warnings)

    def test_weather_m_s_converted_to_kmh(self):
        weather, _ = normalize_weather({
            "latitude": 29.0, "longitude": 77.0,
            "wind_speed_10m": 5.0, "wind_speed_unit": "m/s",
            "wind_direction_10m": 340, "observation_time": "2026-12-05T08:00:00Z",
        })
        assert weather[0].wind_speed_10m == pytest.approx(18.0)

    def test_weather_open_meteo_current_shape(self):
        weather, _ = normalize_weather({
            "latitude": 29.0, "longitude": 77.0,
            "current": {
                "wind_speed_10m": 14.0,
                "wind_direction_10m": 340,
                "time": "2026-12-05T08:00:00Z",
            },
        })
        assert len(weather) == 1
        assert weather[0].wind_direction_10m == 340.0


class TestRegistryTimeout:
    def test_timeout_returns_without_waiting(self):
        registry = Registry()

        def slow(*args, **kwargs):
            time.sleep(2.0)
            return "late"

        registry._functions["fires"] = slow
        registry._sources["fires"] = "person1"
        registry._loaded = True

        start = time.time()
        with pytest.raises(TimeoutError):
            registry.call_with_timeout("fires", "68,6,98,36", 1, timeout=0.2)
        assert time.time() - start < 1.0

    def test_async_callable_resolved(self):
        registry = Registry()

        async def async_fn(x, y=2):
            return x + y

        registry._functions["fires"] = async_fn
        registry._sources["fires"] = "person1"
        registry._loaded = True

        assert registry.call_with_timeout("fires", 1, y=5, timeout=5) == 6


class TestLiveApi:
    """API-level live mode through the real FastAPI app."""

    def _client(self):
        from fastapi.testclient import TestClient
        from app.main import app
        return TestClient(app)

    def test_api_live_incidents(self):
        _install_live_registry(
            realistic_fires, realistic_aq, realistic_weather,
            realistic_clusters, realistic_anomalies,
        )

        with self._client() as client:
            r = client.get("/api/incidents?mode=live&bbox=68,6,98,36&days=1")
            assert r.status_code == 200
            body = r.json()
            assert body["meta"]["data_mode"] == "live"
            assert body["meta"]["integration"]["fires"] == "person1"
            assert body["meta"]["integration"]["fire_clustering"] == "person2"
            assert len(body["data"]["incidents"]) >= 1
            assert "NaN" not in r.text

    def test_api_live_fires_raw_is_json_safe(self):
        def fires_with_wild_raw(bbox, days):
            rows = realistic_fires()["data"]
            rows[0]["raw_extra"] = {
                "numpy_value": np.float32(9.5),
                "timestamp": pd.Timestamp("2026-12-05T09:00:00Z"),
            }
            return rows

        _install_live_registry(
            fires_with_wild_raw, realistic_aq, realistic_weather,
            realistic_clusters, realistic_anomalies,
        )

        with self._client() as client:
            r = client.get("/api/fires?mode=live&bbox=68,6,98,36")
            assert r.status_code == 200
            assert "NaN" not in r.text
            assert "Infinity" not in r.text

    def test_api_live_upstream_down_still_200(self):
        def boom(*args, **kwargs):
            raise RuntimeError("peer is down")

        _install_live_registry(boom, boom, boom, boom, boom)

        with self._client() as client:
            r = client.get("/api/incidents?mode=live&bbox=68,6,98,36")
            assert r.status_code == 200
            body = r.json()
            assert body["meta"]["data_mode"] == "live"
            assert body["meta"]["warnings"]
            assert body["data"]["incidents"] == []


class TestLiveFallbackBehaviour:
    """Live-only fallbacks required by the integration contract."""

    def test_wind_falls_back_to_station_location(self):
        """Centroid weather failure -> station-location weather -> source='station'."""
        calls = []

        def weather_centroid_fails(lat, lon):
            calls.append((lat, lon))
            # Fail around the cluster centroid; succeed at station coordinates
            if abs(lat - 29.0) < 0.3 and abs(lon - 77.01) < 0.3:
                return None
            return realistic_weather(lat, lon)

        _install_live_registry(
            realistic_fires, realistic_aq, weather_centroid_fails,
            realistic_clusters, realistic_anomalies,
        )

        result = run_analysis(mode="live", bbox="68,6,98,36", days=1)

        assert result.incidents, "expected at least one incident"
        inc = result.incidents[0]
        assert inc.relationship is not None
        assert inc.relationship.wind_source_location == "station"
        assert inc.relationship.wind_speed_kmh is not None
        # Station 4242 coordinates must have been queried
        assert any(abs(lat - 28.7) < 1e-6 for lat, _ in calls)

    def test_auto_mode_falls_back_when_records_are_invalid(self):
        """Non-empty but unusable upstream records must still trigger demo fallback."""
        def invalid_fires(bbox, days):
            return [{"lat": 999, "lon": 0, "time": "2026-12-05T08:00:00Z"}]

        def invalid_aq(bbox):
            return [{
                "station_id": "S1", "lat": 0, "lon": 0,
                "parameter": "pm25", "value": "not-a-number",
                "observation_time": "2026-12-05T08:00:00Z",
            }]

        _install_live_registry(
            invalid_fires, invalid_aq, realistic_weather,
            realistic_clusters, realistic_anomalies,
        )

        result = run_analysis(mode="auto", bbox="68,6,98,36", days=1)

        assert result.meta.data_mode == DataMode.DEMO_FALLBACK
        assert any("demo fallback" in w.lower() for w in result.meta.warnings)


class TestUpstreamPayloadShapes:
    """Raw upstream payload shapes that must not silently drop live data."""

    def test_openaq_v3_nested_shape(self):
        from app.integration.normalize import normalize_air_quality

        records, warnings = normalize_air_quality({
            "results": [{
                "locationId": 9876,
                "name": "Delhi ITO",
                "coordinates": {"latitude": 28.7, "longitude": 77.2},
                "parameter": {"name": "PM2.5", "units": "µg/m³"},
                "value": 185.0,
                "datetime": {
                    "utc": "2026-12-05T09:00:00Z",
                    "local": "2026-12-05T14:30:00+05:30",
                },
            }]
        })

        assert len(records) == 1
        rec = records[0]
        assert rec.station_id == "9876"
        assert rec.parameter == "pm25"
        assert rec.unit == "µg/m³"
        assert rec.observation_time == "2026-12-05T09:00:00Z"

    def test_cluster_centroid_derived_from_points(self):
        from app.integration.normalize import normalize_clusters

        clusters, warnings = normalize_clusters([{
            "cluster_id": "c1",
            "points": [
                {"lat": 29.00, "lon": 77.00, "frp": 10},
                {"lat": 29.02, "lon": 77.04, "frp": 12},
            ],
        }], [])

        assert len(clusters) == 1
        assert clusters[0].centroid_lat == pytest.approx(29.01)
        assert clusters[0].centroid_lon == pytest.approx(77.02)
        assert clusters[0].detection_count == 2  # inferred from member points

    def test_anomaly_score_missing_does_not_crash_scoring(self):
        from app.ml.risk_engine import (
            calculate_aq_anomaly_score, ScoringConfig,
            calculate_wind_alignment_score,
        )
        from app.schemas import AirQualityRecord, WindAlignment

        config = ScoringConfig()
        station = AirQualityRecord(
            station_id="S1", latitude=28.7, longitude=77.2,
            parameter="pm25", value=185.0,
            observation_time="2026-12-05T09:00:00Z",
            is_anomaly=True, anomaly_score=None,
        )
        result = calculate_aq_anomaly_score(station, config)
        assert "flagged unusual" in result.detail
        assert "(score" not in result.detail

        wind = calculate_wind_alignment_score(
            WindAlignment.POTENTIALLY_ALIGNED, 5.0, 14.0, config,
            wind_toward=160.0, bearing=155.0,
        )
        assert "160" in wind.detail and "155" in wind.detail

    def test_map_accepts_cluster_points_with_alt_keys(self):
        def alt_clusters(detections):
            return [{
                "cluster_id": "c1",
                "centroid_lat": 29.0,
                "centroid_lon": 77.0,
                "detection_count": len(detections),
                "total_frp": 99.2,
                "first_observation_time": _iso(130),
                "last_observation_time": _iso(10),
                "points": [
                    {"lat": 29.00, "lon": 77.00},
                    {"lat": 29.02, "lon": 77.04},
                ],
            }]

        _install_live_registry(
            realistic_fires, realistic_aq, realistic_weather,
            alt_clusters, realistic_anomalies,
        )

        from fastapi.testclient import TestClient
        from app.main import app
        with TestClient(app) as client:
            r = client.get("/api/map?mode=live&bbox=68,6,98,36")
            assert r.status_code == 200
            body = r.json()
            clusters = body["data"]["layers"]["fire_clusters"]["features"]
            assert len(clusters) == 1
            assert clusters[0]["geometry"] is not None
            assert clusters[0]["geometry"]["type"] == "Polygon"

    def test_api_weather_supports_async_person1(self):
        async def async_weather(lat, lon):
            return realistic_weather(lat, lon)

        _install_live_registry(
            realistic_fires, realistic_aq, async_weather,
            realistic_clusters, realistic_anomalies,
        )

        from fastapi.testclient import TestClient
        from app.main import app
        with TestClient(app) as client:
            r = client.get("/api/weather?lat=29.0&lon=77.0&mode=live")
            assert r.status_code == 200
            body = r.json()
            assert body["data"]["weather"] is not None
            assert body["data"]["weather"]["wind_direction_10m"] == 340.0
            assert body["meta"]["integration"]["weather"] == "person1"
            assert body["meta"]["data_mode"] == "live"


# --- Actual teammate payload shapes ---

def _pydantic_fire_envelope(n: int = 8):
    from pydantic import BaseModel

    class FireRecordModel(BaseModel):
        source: str = "NASA_FIRMS"
        latitude: float
        longitude: float
        observation_time: datetime
        frp: float | None = None
        confidence: str = "nominal"

    class FetchResult(BaseModel):
        records: list[FireRecordModel]

    now = datetime.now(timezone.utc)
    return FetchResult(records=[
        FireRecordModel(
            latitude=29.0,
            longitude=77.0 + (i % 3) * 0.01,
            observation_time=now - timedelta(minutes=15 + i * 10),
            frp=12.0 + i,
            confidence="high",
        )
        for i in range(n)
    ])


def _pydantic_aq_envelope():
    from pydantic import BaseModel

    class AirQualityRecordModel(BaseModel):
        source: str = "OpenAQ"
        station_id: str
        latitude: float
        longitude: float
        parameter: str
        value: float
        unit: str = "ug/m3"
        observation_time: datetime

    class FetchResult(BaseModel):
        records: list[AirQualityRecordModel]

    now = datetime.now(timezone.utc)
    return FetchResult(records=[
        AirQualityRecordModel(
            station_id="4242", latitude=28.7, longitude=77.2,
            parameter="pm25", value=185.0,
            observation_time=now - timedelta(minutes=20),
        ),
        AirQualityRecordModel(
            station_id="DELHI_002", latitude=29.3, longitude=76.9,
            parameter="pm25", value=42.0,
            observation_time=now - timedelta(minutes=25),
        ),
    ])


def _pydantic_weather_envelope(lat: float, lon: float):
    from pydantic import BaseModel

    class WeatherRecordModel(BaseModel):
        source: str = "Open-Meteo"
        latitude: float
        longitude: float
        wind_speed_10m: float
        wind_direction_10m: float
        observation_time: datetime

    class FetchResult(BaseModel):
        records: list[WeatherRecordModel]

    return FetchResult(records=[
        WeatherRecordModel(
            latitude=lat, longitude=lon,
            wind_speed_10m=14.0, wind_direction_10m=340.0,
            observation_time=datetime.now(timezone.utc) - timedelta(minutes=10),
        )
    ])


class TestActualTeammatePayloads:
    """Person 1 and Person 2 return Pydantic models / different names."""

    def test_person1_fetch_result_envelope_normalizes(self):
        fires, fire_warnings = normalize_fires(_pydantic_fire_envelope())
        aq, aq_warnings = normalize_air_quality(_pydantic_aq_envelope())
        weather, weather_warnings = normalize_weather(
            _pydantic_weather_envelope(29.0, 77.0)
        )

        assert len(fires) == 8
        assert len(aq) == 2
        assert len(weather) == 1
        assert weather[0].wind_speed_10m == 14.0
        assert weather[0].wind_direction_10m == 340.0
        assert not any("missing" in w for w in fire_warnings + aq_warnings + weather_warnings)

    def test_registry_adapts_person1_weather_points_signature(self):
        seen = {}

        def person1_weather(points):
            seen["points"] = points
            return _pydantic_weather_envelope(points[0][0], points[0][1])

        registry = Registry()
        registry._loaded = True
        registry._functions["weather"] = person1_weather
        registry._sources["weather"] = "person1"

        raw = registry.call_with_timeout("weather", 29.0, 77.0)
        records, _ = normalize_weather(raw)

        assert seen["points"] == [(29.0, 77.0)]
        assert len(records) == 1
        assert records[0].latitude == 29.0

    def test_person2_actual_cluster_payload_normalizes(self):
        now = datetime.now(timezone.utc)
        detections = [
            {
                "cluster_id": 1,
                "latitude": 29.0 + i * 0.01,
                "longitude": 77.0 + i * 0.01,
                "frp": 10.0 + i,
                "observation_time": (now - timedelta(minutes=20 + i)).isoformat(),
            }
            for i in range(3)
        ]
        raw = {
            "clusters": [{
                "cluster_id": 1,
                "detection_count": 3,
                "centroid_latitude": 29.01,
                "centroid_longitude": 77.01,
                "average_frp": 11.0,
                "maximum_frp": 12.0,
                "first_observation_time": (now - timedelta(minutes=22)).isoformat(),
                "last_observation_time": (now - timedelta(minutes=20)).isoformat(),
            }],
            "detections": detections,
        }

        clusters, warnings = normalize_clusters(raw)

        assert len(clusters) == 1
        cluster = clusters[0]
        assert cluster.detection_count == 3
        assert cluster.total_frp == pytest.approx(33.0)
        assert cluster.max_frp == pytest.approx(12.0)
        assert cluster.points and len(cluster.points) == 3
        assert not any("error" in w for w in warnings)

    def test_person2_actual_anomaly_payload_normalizes(self):
        now = datetime.now(timezone.utc)
        raw = {
            "anomalies": [{
                "station_id": "4242",
                "latitude": 28.7,
                "longitude": 77.2,
                "parameter": "pm25",
                "measured_value": 185.0,
                "unit": "ug/m3",
                "anomaly_label": -1,
                "anomaly_score": -0.5,
                "observation_time": (now - timedelta(minutes=20)).isoformat(),
                "status": "anomaly",
                "execution_mode": "isolation_forest",
            }]
        }

        anomalies, warnings = normalize_anomalies(raw)

        assert len(anomalies) == 1
        assert anomalies[0].station_id == "4242"
        assert anomalies[0].is_anomaly is True
        assert anomalies[0].anomaly_score == pytest.approx(0.5)
        assert anomalies[0].method == "isolation_forest"
        assert not any("missing" in w or "error" in w for w in warnings)

    def test_registry_discovers_actual_person2_module_names(self, monkeypatch):
        import app.integration.registry as registry_module

        class ClusteringModule:
            @staticmethod
            def detect_fire_clusters(data):
                return {"clusters": [], "detections": []}

        class AnomalyModule:
            @staticmethod
            def detect_air_quality_anomalies(data):
                return {"anomalies": []}

        def fake_import(name):
            if name == "app.ml.fire_clustering":
                return ClusteringModule
            if name == "app.ml.aq_anomaly_detection":
                return AnomalyModule
            raise ImportError(name)

        monkeypatch.setattr(registry_module.importlib, "import_module", fake_import)

        registry = Registry()
        sources = registry.load()

        assert sources["fire_clustering"] == "person2"
        assert sources["anomaly_detection"] == "person2"

    def test_live_pipeline_accepts_actual_teammate_shapes(self):
        def person1_fires(bbox, days):
            return _pydantic_fire_envelope()

        def person1_aq(bbox):
            return _pydantic_aq_envelope()

        def person1_weather(points):
            lat, lon = points[0]
            return _pydantic_weather_envelope(lat, lon)

        def person2_clusters(detections):
            now = datetime.now(timezone.utc)
            return {
                "clusters": [{
                    "cluster_id": 0,
                    "detection_count": len(detections),
                    "centroid_latitude": 29.0,
                    "centroid_longitude": 77.0,
                    "average_frp": 15.0,
                    "maximum_frp": 19.0,
                    "first_observation_time": (
                        now - timedelta(minutes=90)
                    ).isoformat(),
                    "last_observation_time": (
                        now - timedelta(minutes=15)
                    ).isoformat(),
                }],
                "detections": [
                    {**det, "cluster_id": 0} for det in detections
                ],
            }

        def person2_anomalies(readings):
            return {
                "anomalies": [
                    {
                        "station_id": r["station_id"],
                        "latitude": r["latitude"],
                        "longitude": r["longitude"],
                        "parameter": r["parameter"],
                        "measured_value": r["value"],
                        "unit": r["unit"],
                        "anomaly_label": -1 if i == 0 else 1,
                        "anomaly_score": -0.8 if i == 0 else 0.2,
                        "observation_time": r["observation_time"],
                        "status": "anomaly" if i == 0 else "normal",
                        "execution_mode": "isolation_forest",
                    }
                    for i, r in enumerate(readings)
                ]
            }

        _install_live_registry(
            person1_fires, person1_aq, person1_weather,
            person2_clusters, person2_anomalies,
        )

        result = run_analysis(mode="live", bbox="68,6,98,36", days=1)

        assert result.meta.data_mode == DataMode.LIVE
        assert result.meta.integration.fire_clustering == "person2"
        assert result.meta.integration.anomaly_detection == "person2"
        assert result.incidents, "expected incidents from actual teammate shapes"
        assert any(
            inc.air_quality_anomaly_detected is True
            for inc in result.incidents
        )

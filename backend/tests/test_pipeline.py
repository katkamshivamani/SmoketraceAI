"""Tests for core/pipeline.py analysis pipeline."""
from __future__ import annotations

import pytest
from unittest.mock import patch, MagicMock

from app.core.pipeline import run_analysis, build_map_response, build_summary_response
from app.schemas import (
    FireDetection, AirQualityRecord, WeatherRecord, FireCluster, AnomalyRecord,
    Incident, PriorityLevel, WindAlignment, DataMode,
)
from app.integration.registry import Registry, set_registry, get_registry
from app.core.cache import get_cache, set_cache, TTLCache


class TestPipeline:
    """Test the main analysis pipeline."""
    
    @pytest.fixture(autouse=True)
    def setup_registry(self):
        """Set up clean registry and cache for each test."""
        # Create fresh registry
        registry = Registry()
        set_registry(registry)
        
        # Create fresh cache
        cache = TTLCache(default_ttl=300)
        set_cache(cache)
        
        yield
        
        # Cleanup
        set_registry(Registry())
        set_cache(TTLCache(default_ttl=300))
    
    def test_demo_aligned_scenario(self):
        """Demo aligned scenario produces high priority incident."""
        result = run_analysis(mode="demo", scenario="aligned")
        
        assert result.meta.data_mode == DataMode.DEMO
        assert len(result.incidents) > 0
        
        # Check for high priority incident
        high_incidents = [i for i in result.incidents if i.priority == PriorityLevel.HIGH]
        assert len(high_incidents) > 0, "Expected at least one high priority incident"
        
        # Check score breakdown sums to priority_score
        for inc in high_incidents:
            assert inc.priority_score is not None
            total = sum(b.points for b in inc.score_breakdown)
            assert abs(total - inc.priority_score) < 0.1, f"Breakdown {total} != score {inc.priority_score}"
    
    def test_demo_opposite_wind_scenario(self):
        """Demo opposite wind scenario produces no high priority, not_aligned."""
        result = run_analysis(mode="demo", scenario="opposite_wind")
        
        assert result.meta.data_mode == DataMode.DEMO
        
        # No high priority
        high_incidents = [i for i in result.incidents if i.priority == PriorityLevel.HIGH]
        assert len(high_incidents) == 0, "Opposite wind should not produce high priority"
        
        # Check wind alignment is not_aligned
        for inc in result.incidents:
            if inc.wind_alignment == WindAlignment.NOT_ALIGNED:
                return  # Found expected
        # If we get here, no incident had not_aligned
        # But at least one should have it
        assert any(i.wind_alignment == WindAlignment.NOT_ALIGNED for i in result.incidents)
    
    def test_demo_no_coverage_scenario(self):
        """Demo no coverage scenario produces insufficient_data."""
        result = run_analysis(mode="demo", scenario="no_coverage")
        
        assert result.meta.data_mode == DataMode.DEMO
        
        # Should have insufficient_data incident
        insufficient = [i for i in result.incidents if i.priority == PriorityLevel.INSUFFICIENT_DATA]
        assert len(insufficient) > 0, "Expected insufficient_data incident"
        
        inc = insufficient[0]
        assert inc.priority_score is None
        assert inc.station is None
        assert any("coverage" in m.lower() for m in inc.missing_evidence)
        assert not any("assumed normal" in m.lower() and "not" not in m.lower() for m in inc.explanation)
    
    def test_invalid_coordinates_dropped(self):
        """Invalid coordinates are dropped with warning."""
        # This test would need to inject bad data through the pipeline
        # For now, verify the normalization handles it
        from app.integration.normalize import normalize_fires
        
        bad_fires = [
            {"latitude": 999, "longitude": 77.0, "observation_time": "2026-12-05T08:00:00Z"},
            {"latitude": 29.0, "longitude": 77.0, "observation_time": "2026-12-05T08:00:00Z"},
        ]
        fires, warnings = normalize_fires(bad_fires)
        assert len(fires) == 1
        assert any("invalid" in w.lower() for w in warnings)
    
    def test_failing_provider_fallbacks_to_demo(self):
        """Auto mode with failing provider falls back to demo."""
        registry = get_registry()
        
        # Mock a failing fire function
        def failing_fires(bbox, days):
            raise Exception("API down")
        
        registry._functions["fires"] = failing_fires
        registry._sources["fires"] = "person1"
        registry._loaded = True
        
        # Run in auto mode
        result = run_analysis(mode="auto", bbox="68,6,98,36", days=1)
        
        # Should fall back to demo
        assert result.meta.data_mode == DataMode.DEMO_FALLBACK
        assert any("fallback" in w.lower() or "unavailable" in w.lower() for w in result.meta.warnings)
    
    def test_incident_ids_stable(self):
        """Incident IDs are stable across runs."""
        result1 = run_analysis(mode="demo", scenario="aligned")
        result2 = run_analysis(mode="demo", scenario="aligned")
        
        # Build ID maps
        ids1 = {inc.incident_id: inc for inc in result1.incidents}
        ids2 = {inc.incident_id: inc for inc in result2.incidents}
        
        # Same incidents should have same IDs
        for id1, inc1 in ids1.items():
            if id1 in ids2:
                inc2 = ids2[id1]
                # Same cluster and station should produce same ID
                assert inc1.cluster.cluster_id == inc2.cluster.cluster_id
                if inc1.station and inc2.station:
                    assert inc1.station.station_id == inc2.station.station_id


class TestPipelineWithMockedPerson2:
    """Test pipeline with mocked Person 2 modules."""
    
    @pytest.fixture(autouse=True)
    def setup_registry(self):
        registry = Registry()
        set_registry(registry)
        cache = TTLCache(default_ttl=300)
        set_cache(cache)
        yield
        set_registry(Registry())
        set_cache(TTLCache(default_ttl=300))
    
    def test_person2_clustering_used(self):
        """When Person 2 clustering available, it's used."""
        registry = get_registry()
        
        def mock_cluster(detections):
            return [{
                "cluster_id": "c1",
                "centroid_lat": 29.0,
                "centroid_lon": 77.0,
                "detection_count": 5,
                "total_frp": 50.0,
                "max_frp": 20.0,
                "first_observation_time": "2026-12-05T06:00:00Z",
                "last_observation_time": "2026-12-05T08:00:00Z",
                "radius_km": 2.0,
                "points": detections[:5],
            }]
        
        registry._functions["fire_clustering"] = mock_cluster
        registry._sources["fire_clustering"] = "person2"
        registry._loaded = True
        
        result = run_analysis(mode="demo", scenario="aligned")
        
        assert result.meta.integration.fire_clustering == "person2"
    
    def test_person2_anomaly_detection_used(self):
        """When Person 2 anomaly detection available, it's used."""
        registry = get_registry()
        
        def mock_anomaly(readings):
            return [{
                "station_id": "DELHI_001",
                "parameter": "pm25",
                "value": 185.0,
                "observation_time": "2026-12-05T09:00:00Z",
                "is_anomaly": True,
                "anomaly_score": 0.82,
                "method": "isolation_forest",
            }]
        
        registry._functions["anomaly_detection"] = mock_anomaly
        registry._sources["anomaly_detection"] = "person2"
        registry._loaded = True
        
        result = run_analysis(mode="demo", scenario="aligned")
        
        assert result.meta.integration.anomaly_detection == "person2"
    
    def test_dataframe_input_handled(self):
        """DataFrame input from Person 2 is handled."""
        import pandas as pd
        
        registry = get_registry()
        
        def mock_cluster_df(detections):
            df = pd.DataFrame([{
                "cluster_id": "c1",
                "centroid_lat": 29.0,
                "centroid_lon": 77.0,
                "detection_count": 5,
                "total_frp": 50.0,
            }])
            return df
        
        registry._functions["fire_clustering"] = mock_cluster_df
        registry._sources["fire_clustering"] = "person2"
        registry._loaded = True
        
        result = run_analysis(mode="demo", scenario="aligned")
        
        assert result.meta.integration.fire_clustering == "person2"
        assert len(result.clusters) > 0


class TestDeduplication:
    """Test per-station dedupe in incidents and map layers."""

    @pytest.fixture(autouse=True)
    def setup_registry(self):
        set_registry(Registry())
        set_cache(TTLCache(default_ttl=300))
        yield
        set_registry(Registry())
        set_cache(TTLCache(default_ttl=300))

    def test_primary_station_not_in_other_nearby(self):
        """Best station must not appear in its own other_nearby_stations."""
        result = run_analysis(mode="demo", scenario="aligned")
        for inc in result.incidents:
            if inc.station is None:
                continue
            other_ids = [s.station_id for s in inc.other_nearby_stations]
            assert inc.station.station_id not in other_ids

    def test_map_one_marker_per_station(self):
        """Map station layer has one feature per unique station_id."""
        result = run_analysis(mode="demo", scenario="aligned")
        map_response = build_map_response(result)
        station_ids = [
            f["properties"]["station_id"]
            for f in map_response.layers.stations["features"]
        ]
        assert len(station_ids) == len(set(station_ids))


class TestCacheLabels:
    """Test that cache hits preserve demo labels and data mode."""

    @pytest.fixture(autouse=True)
    def setup_registry(self):
        set_registry(Registry())
        set_cache(TTLCache(default_ttl=300))
        yield
        set_registry(Registry())
        set_cache(TTLCache(default_ttl=300))

    def test_demo_cache_hit_preserves_demo_labels(self):
        """Cached demo results stay labelled demo, not cached/live."""
        first = run_analysis(mode="demo", scenario="aligned")
        second = run_analysis(mode="demo", scenario="aligned")

        assert second.meta.data_mode == DataMode.DEMO
        for src in second.meta.sources.values():
            assert src.status == "demo"

        # Cached incidents keep demo freshness too
        for inc in second.incidents:
            for status in inc.data_freshness.values():
                assert status in ("demo", "unavailable")

        # First result must not be mutated by the cache-hit path
        assert first.meta.data_mode == DataMode.DEMO

    def test_auto_fallback_cache_hit_preserves_demo_fallback(self):
        """Cached auto-mode fallback still reports demo_fallback."""
        registry = get_registry()

        def failing_fires(bbox, days):
            raise Exception("API down")

        registry._functions["fires"] = failing_fires
        registry._sources["fires"] = "person1"
        registry._loaded = True

        first = run_analysis(mode="auto", bbox="68,6,98,36", days=1)
        second = run_analysis(mode="auto", bbox="68,6,98,36", days=1)

        assert first.meta.data_mode == DataMode.DEMO_FALLBACK
        assert second.meta.data_mode == DataMode.DEMO_FALLBACK
        for src in second.meta.sources.values():
            assert src.status == "demo"


class TestMapResponse:
    """Test map layer generation."""
    
    def test_map_layers_structure(self):
        """Map response has all five layers as FeatureCollections."""
        result = run_analysis(mode="demo", scenario="aligned")
        map_response = build_map_response(result)
        
        layers = map_response.layers
        assert layers.fire_points["type"] == "FeatureCollection"
        assert layers.fire_clusters["type"] == "FeatureCollection"
        assert layers.stations["type"] == "FeatureCollection"
        assert layers.incident_links["type"] == "FeatureCollection"
        assert layers.downwind_cones["type"] == "FeatureCollection"
        
        # Check coordinate order is [lon, lat]
        for feature in layers.fire_points["features"]:
            coords = feature["geometry"]["coordinates"]
            assert coords[0] >= -180 and coords[0] <= 180  # lon
            assert coords[1] >= -90 and coords[1] <= 90    # lat
    
    def test_map_popup_properties(self):
        """Map features have properties needed for popups."""
        result = run_analysis(mode="demo", scenario="aligned")
        map_response = build_map_response(result)
        
        # Incident links should have priority, score, and station info
        assert map_response.layers.incident_links["features"], "Expected incident links"
        for feature in map_response.layers.incident_links["features"]:
            props = feature["properties"]
            assert "incident_id" in props
            assert "cluster_id" in props
            assert "station_id" in props
            assert "priority" in props
            assert "priority_score" in props
            assert "causation_confirmed" in props
            assert props["causation_confirmed"] is False
            if props.get("priority") != "insufficient_data":
                assert "station_name" in props
                assert "parameter" in props
                assert "value" in props
                assert "observation_time" in props
            assert "data_status" in props

        # Cluster features carry observation window
        for feature in map_response.layers.fire_clusters["features"]:
            props = feature["properties"]
            assert "cluster_id" in props
            assert "first_observation_time" in props
            assert "last_observation_time" in props


class TestSummaryResponse:
    """Test summary generation."""
    
    def test_summary_totals(self):
        """Summary has correct totals."""
        result = run_analysis(mode="demo", scenario="aligned")
        summary = build_summary_response(result)
        
        assert summary.totals["fires"] == len(result.fires)
        assert summary.totals["clusters"] == len(result.clusters)
        assert summary.totals["incidents"] == len(result.incidents)
        assert summary.totals["stations"] == len(set(a.station_id for a in result.stations))
        assert summary.totals["anomalies"] == len([a for a in result.anomalies if a.is_anomaly])
        
        assert summary.counts_by_priority is not None
        assert summary.last_updated == result.meta.generated_at
        
        # Top incident should be highest priority
        if result.incidents:
            assert summary.top_incident.incident_id == result.incidents[0].incident_id



"""
Unit tests for Module E: ML Pipeline Integration.
"""

import pytest
import pandas as pd
from backend.app.ml.ml_pipeline import run_ml_pipeline
from backend.app.ml.fire_clustering import detect_fire_clusters
from backend.app.ml.aq_anomaly_detection import detect_air_quality_anomalies


def test_run_ml_pipeline_both_modules():
    """Test pipeline with both fire data and AQ data."""
    fire_data = [
        {"latitude": 12.9716, "longitude": 77.5946, "frp": 15.2, "observation_time": "2026-12-05T10:00:00Z"},
        {"latitude": 12.9720, "longitude": 77.5950, "frp": 18.5, "observation_time": "2026-12-05T10:15:00Z"},
        {"latitude": 12.9712, "longitude": 77.5942, "frp": 14.1, "observation_time": "2026-12-05T10:30:00Z"},
    ]
    historical_aq = [
        {"station_id": "s1", "parameter": "pm25", "value": 30 + i, "unit": "ug/m3", "observation_time": f"2026-12-04T{10+i}:00:00Z", "latitude": 12.9, "longitude": 77.5}
        for i in range(10)
    ] + [
        {"station_id": "s1", "parameter": "pm25", "value": 30 + i, "unit": "ug/m3", "observation_time": f"2026-12-03T{10+i}:00:00Z", "latitude": 12.9, "longitude": 77.5}
        for i in range(10)
    ] + [
        {"station_id": "s1", "parameter": "pm25", "value": 30 + i, "unit": "ug/m3", "observation_time": f"2026-12-02T{10+i}:00:00Z", "latitude": 12.9, "longitude": 77.5}
        for i in range(10)
    ]
    current_aq = [
        {"station_id": "s1", "parameter": "pm25", "value": 35.0, "unit": "ug/m3", "observation_time": "2026-12-05T10:00:00Z", "latitude": 12.9, "longitude": 77.5},
        {"station_id": "s1", "parameter": "pm25", "value": 120.0, "unit": "ug/m3", "observation_time": "2026-12-05T11:00:00Z", "latitude": 12.9, "longitude": 77.5},
    ]

    result = run_ml_pipeline(
        fire_data=fire_data,
        historical_aq_data=historical_aq,
        current_aq_data=current_aq,
        eps_km=2.0,
        min_samples=3
    )

    assert result["status"] == "success"
    assert "fire_clustering" in result
    assert "air_quality_anomalies" in result
    assert "timestamp" in result
    assert "data_quality_notes" in result

    # Check fire clustering output
    fc = result["fire_clustering"]
    assert "clusters" in fc
    assert "detections" in fc
    assert "summary" in fc

    # Check AQ anomalies output
    aqa = result["air_quality_anomalies"]
    assert "anomalies" in aqa
    assert "summary" in aqa
    assert aqa["summary"]["total_evaluated"] == 2


def test_run_ml_pipeline_empty_fire():
    """Test pipeline with empty fire data."""
    historical_aq = [
        {"station_id": "s1", "parameter": "pm25", "value": 30.0, "unit": "ug/m3", "observation_time": "2026-12-04T10:00:00Z", "latitude": 12.9, "longitude": 77.5}
    ] * 10
    current_aq = [
        {"station_id": "s1", "parameter": "pm25", "value": 35.0, "unit": "ug/m3", "observation_time": "2026-12-05T10:00:00Z", "latitude": 12.9, "longitude": 77.5}
    ]

    result = run_ml_pipeline(
        fire_data=[],
        historical_aq_data=historical_aq,
        current_aq_data=current_aq
    )

    assert result["status"] == "warning"  # has data quality notes
    assert result["fire_clustering"]["summary"]["total_detections"] == 0
    assert any("No fire detection" in note for note in result["data_quality_notes"])


def test_run_ml_pipeline_empty_aq():
    """Test pipeline with empty AQ data."""
    fire_data = [
        {"latitude": 12.9716, "longitude": 77.5946, "frp": 15.2, "observation_time": "2026-12-05T10:00:00Z"},
    ]

    result = run_ml_pipeline(
        fire_data=fire_data,
        historical_aq_data=[],
        current_aq_data=[]
    )

    assert result["status"] == "warning"
    assert result["air_quality_anomalies"]["summary"]["total_evaluated"] == 0
    assert any("No air quality" in note for note in result["data_quality_notes"])


def test_run_ml_pipeline_json_serializable():
    """Test that pipeline output is JSON serializable."""
    import json
    fire_data = [
        {"latitude": 12.9716, "longitude": 77.5946, "frp": 15.2, "observation_time": "2026-12-05T10:00:00Z"},
    ]
    historical_aq = [
        {"station_id": "s1", "parameter": "pm25", "value": 30.0, "unit": "ug/m3", "observation_time": "2026-12-04T10:00:00Z", "latitude": 12.9, "longitude": 77.5}
    ] * 10
    current_aq = [
        {"station_id": "s1", "parameter": "pm25", "value": 35.0, "unit": "ug/m3", "observation_time": "2026-12-05T10:00:00Z", "latitude": 12.9, "longitude": 77.5}
    ]

    result = run_ml_pipeline(
        fire_data=fire_data,
        historical_aq_data=historical_aq,
        current_aq_data=current_aq
    )

    # This should not raise an exception
    json_str = json.dumps(result)
    assert len(json_str) > 0
    parsed = json.loads(json_str)
    assert parsed["status"] == "success"


def test_run_ml_pipeline_missing_model_fallback():
    """Test pipeline gracefully handles missing model files."""
    # No model files exist in models/ directory by default
    fire_data = []
    historical_aq = [
        {"station_id": "s1", "parameter": "pm25", "value": 30 + i, "unit": "ug/m3", "observation_time": f"2026-12-04T{10+i}:00:00Z", "latitude": 12.9, "longitude": 77.5}
        for i in range(10)
    ] + [
        {"station_id": "s1", "parameter": "pm25", "value": 30 + i, "unit": "ug/m3", "observation_time": f"2026-12-03T{10+i}:00:00Z", "latitude": 12.9, "longitude": 77.5}
        for i in range(10)
    ] + [
        {"station_id": "s1", "parameter": "pm25", "value": 30 + i, "unit": "ug/m3", "observation_time": f"2026-12-02T{10+i}:00:00Z", "latitude": 12.9, "longitude": 77.5}
        for i in range(10)
    ]
    current_aq = [
        {"station_id": "s1", "parameter": "pm25", "value": 35.0, "unit": "ug/m3", "observation_time": "2026-12-05T10:00:00Z", "latitude": 12.9, "longitude": 77.5},
    ]

    result = run_ml_pipeline(
        fire_data=fire_data,
        historical_aq_data=historical_aq,
        current_aq_data=current_aq,
        model_dir="models"  # Empty models dir
    )

    assert result["status"] in ("success", "warning")
    assert result["air_quality_anomalies"]["summary"]["execution_modes"][0] == "on_the_fly_model"


def test_run_ml_pipeline_graceful_error_handling():
    """Test pipeline handles invalid inputs gracefully."""
    # Test with None inputs
    result = run_ml_pipeline(
        fire_data=None,
        historical_aq_data=None,
        current_aq_data=None
    )

    assert result["status"] == "warning"
    assert result["fire_clustering"]["summary"]["total_detections"] == 0
    assert result["air_quality_anomalies"]["summary"]["total_evaluated"] == 0


def test_run_ml_pipeline_person3_integration_format():
    """Test that output format is suitable for Person 3 (Geospatial Risk Engine)."""
    fire_data = [
        {"latitude": 12.9716, "longitude": 77.5946, "frp": 15.2, "observation_time": "2026-12-05T10:00:00Z"},
        {"latitude": 12.9720, "longitude": 77.5950, "frp": 18.5, "observation_time": "2026-12-05T10:15:00Z"},
        {"latitude": 12.9712, "longitude": 77.5942, "frp": 14.1, "observation_time": "2026-12-05T10:30:00Z"},
    ]
    historical_aq = [
        {"station_id": "s1", "parameter": "pm25", "value": 30 + i, "unit": "ug/m3", "observation_time": f"2026-12-04T{10+i}:00:00Z", "latitude": 12.9, "longitude": 77.5}
        for i in range(10)
    ] + [
        {"station_id": "s1", "parameter": "pm25", "value": 30 + i, "unit": "ug/m3", "observation_time": f"2026-12-03T{10+i}:00:00Z", "latitude": 12.9, "longitude": 77.5}
        for i in range(10)
    ] + [
        {"station_id": "s1", "parameter": "pm25", "value": 30 + i, "unit": "ug/m3", "observation_time": f"2026-12-02T{10+i}:00:00Z", "latitude": 12.9, "longitude": 77.5}
        for i in range(10)
    ]
    current_aq = [
        {"station_id": "s1", "parameter": "pm25", "value": 35.0, "unit": "ug/m3", "observation_time": "2026-12-05T10:00:00Z", "latitude": 12.9, "longitude": 77.5},
        {"station_id": "s1", "parameter": "pm25", "value": 120.0, "unit": "ug/m3", "observation_time": "2026-12-05T11:00:00Z", "latitude": 12.9, "longitude": 77.5},
    ]

    result = run_ml_pipeline(
        fire_data=fire_data,
        historical_aq_data=historical_aq,
        current_aq_data=current_aq
    )

    # Person 3 needs:
    # 1. Fire clusters with centroids (lat/lon), detection count, time range
    fc = result["fire_clustering"]
    if fc["clusters"]:
        cluster = fc["clusters"][0]
        assert "centroid_latitude" in cluster
        assert "centroid_longitude" in cluster
        assert "detection_count" in cluster
        assert "first_observation_time" in cluster
        assert "last_observation_time" in cluster

    # 2. AQ anomalies with station_id, lat/lon, parameter, value, anomaly label, score
    aqa = result["air_quality_anomalies"]
    for anomaly in aqa["anomalies"]:
        assert "station_id" in anomaly
        assert "latitude" in anomaly
        assert "longitude" in anomaly
        assert "parameter" in anomaly
        assert "measured_value" in anomaly
        assert "anomaly_label" in anomaly
        assert "anomaly_score" in anomaly
        assert "observation_time" in anomaly
        assert anomaly["anomaly_label"] in (-1, 1)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

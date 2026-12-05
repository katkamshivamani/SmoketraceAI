"""
Unit tests for Module B: Air Quality Anomaly Detection (Isolation Forest & Fallback).
"""

import pytest
import numpy as np
import pandas as pd
from backend.app.ml.aq_anomaly_detection import detect_air_quality_anomalies
from backend.app.ml.feature_engineering import validate_and_clean_aq_data, normalize_parameter


def test_normalize_parameter():
    """Test parameter normalization."""
    assert normalize_parameter("PM2.5") == "pm25"
    assert normalize_parameter("pm25") == "pm25"
    assert normalize_parameter("PM10") == "pm10"
    assert normalize_parameter("pm10") == "pm10"
    assert normalize_parameter("unknown") == "unknown"


def test_validate_and_clean_aq_data():
    """Test AQ data validation and cleaning."""
    raw = [
        {"station_id": "s1", "parameter": "pm25", "value": 50.0, "unit": "ug/m3", "observation_time": "2026-12-05T10:00:00Z", "latitude": 12.9, "longitude": 77.5},
        {"station_id": "s1", "parameter": "pm10", "value": -5.0, "unit": "ug/m3", "observation_time": "2026-12-05T10:00:00Z", "latitude": 12.9, "longitude": 77.5},  # negative
        {"station_id": "s2", "parameter": "pm25", "value": None, "unit": "ug/m3", "observation_time": "2026-12-05T10:00:00Z", "latitude": 13.0, "longitude": 77.6},  # missing value
        {"station_id": "s3", "parameter": "pm25", "value": 100.0, "unit": "ug/m3", "observation_time": "2026-12-05T10:00:00Z", "latitude": 13.1, "longitude": 77.7},
    ]
    df = validate_and_clean_aq_data(raw)
    assert len(df) == 2  # only valid records kept
    assert list(df["station_id"]) == ["s1", "s3"]


def test_empty_aq_data():
    """Test empty air quality data input."""
    result = detect_air_quality_anomalies(historical_data=[], current_data=[])
    assert result["summary"]["total_evaluated"] == 0
    assert result["anomalies"] == []


def test_insufficient_historical_data_fallback(tmp_path):
    """Test fallback heuristic mode when historical data is insufficient for ML."""
    # Only 2 historical points - below the 5-sample threshold
    historical = [
        {"station_id": "s1", "parameter": "pm25", "value": 30.0, "unit": "ug/m3", "observation_time": "2026-12-04T10:00:00Z", "latitude": 12.9, "longitude": 77.5},
        {"station_id": "s1", "parameter": "pm25", "value": 35.0, "unit": "ug/m3", "observation_time": "2026-12-04T11:00:00Z", "latitude": 12.9, "longitude": 77.5},
    ]
    current = [
        {"station_id": "s1", "parameter": "pm25", "value": 32.0, "unit": "ug/m3", "observation_time": "2026-12-05T10:00:00Z", "latitude": 12.9, "longitude": 77.5},  # normal
        {"station_id": "s1", "parameter": "pm25", "value": 85.0, "unit": "ug/m3", "observation_time": "2026-12-05T11:00:00Z", "latitude": 12.9, "longitude": 77.5},  # anomaly
    ]
    # Use an empty model dir so no saved model interferes with the fallback path
    result = detect_air_quality_anomalies(
        historical_data=historical,
        current_data=current,
        model_dir=str(tmp_path)
    )
    assert result["summary"]["total_evaluated"] == 2
    assert result["summary"]["anomaly_count"] == 1
    assert result["summary"]["normal_count"] == 1
    assert result["anomalies"][0]["status"] == "normal"
    assert result["anomalies"][1]["status"] == "anomaly"
    assert "fallback_heuristic" in result["anomalies"][1]["execution_mode"]


def test_normal_and_anomalous_measurements_pm25():
    """Test detection of normal and unusual PM2.5 measurements with sufficient history."""
    # Need more historical data for Isolation Forest to work reliably (min ~30 samples)
    historical = [
        {"station_id": "s1", "parameter": "pm25", "value": 30 + i, "unit": "ug/m3", "observation_time": f"2026-12-04T{10+i}:00:00Z", "latitude": 12.9, "longitude": 77.5}
        for i in range(10)
    ] + [
        {"station_id": "s1", "parameter": "pm25", "value": 30 + i, "unit": "ug/m3", "observation_time": f"2026-12-03T{10+i}:00:00Z", "latitude": 12.9, "longitude": 77.5}
        for i in range(10)
    ] + [
        {"station_id": "s1", "parameter": "pm25", "value": 30 + i, "unit": "ug/m3", "observation_time": f"2026-12-02T{10+i}:00:00Z", "latitude": 12.9, "longitude": 77.5}
        for i in range(10)
    ]
    current = [
        {"station_id": "s1", "parameter": "pm25", "value": 35.0, "unit": "ug/m3", "observation_time": "2026-12-05T10:00:00Z", "latitude": 12.9, "longitude": 77.5},  # normal
        {"station_id": "s1", "parameter": "pm25", "value": 120.0, "unit": "ug/m3", "observation_time": "2026-12-05T11:00:00Z", "latitude": 12.9, "longitude": 77.5},  # anomaly
    ]
    result = detect_air_quality_anomalies(historical_data=historical, current_data=current)
    assert result["summary"]["total_evaluated"] == 2
    # At least one anomaly expected
    assert result["summary"]["anomaly_count"] >= 1
    # Check status values
    statuses = [a["status"] for a in result["anomalies"]]
    assert "anomaly" in statuses
    assert "normal" in statuses


def test_pm25_and_pm10_separation():
    """Test that PM2.5 and PM10 are processed separately."""
    historical = [
        {"station_id": "s1", "parameter": "pm25", "value": 30.0, "unit": "ug/m3", "observation_time": "2026-12-04T10:00:00Z", "latitude": 12.9, "longitude": 77.5},
        {"station_id": "s1", "parameter": "pm10", "value": 60.0, "unit": "ug/m3", "observation_time": "2026-12-04T10:00:00Z", "latitude": 12.9, "longitude": 77.5},
    ] * 3  # 6 points each (enough for ML)
    current = [
        {"station_id": "s1", "parameter": "pm25", "value": 100.0, "unit": "ug/m3", "observation_time": "2026-12-05T10:00:00Z", "latitude": 12.9, "longitude": 77.5},
        {"station_id": "s1", "parameter": "pm10", "value": 200.0, "unit": "ug/m3", "observation_time": "2026-12-05T10:00:00Z", "latitude": 12.9, "longitude": 77.5},
    ]
    result = detect_air_quality_anomalies(historical_data=historical, current_data=current)
    assert result["summary"]["total_evaluated"] == 2
    params = [a["parameter"] for a in result["anomalies"]]
    assert "pm25" in params
    assert "pm10" in params


def test_different_monitoring_stations():
    """Test that different stations maintain separate baselines."""
    # Need more historical data for Isolation Forest to work reliably
    historical = []
    for day in ["2026-12-04", "2026-12-03", "2026-12-02"]:
        for i in range(5):
            historical.append({"station_id": "s1", "parameter": "pm25", "value": 20.0 + i, "unit": "ug/m3", "observation_time": f"{day}T{10+i}:00:00Z", "latitude": 12.9, "longitude": 77.5})
            historical.append({"station_id": "s2", "parameter": "pm25", "value": 80.0 + i, "unit": "ug/m3", "observation_time": f"{day}T{10+i}:00:00Z", "latitude": 13.0, "longitude": 77.6})
    current = [
        {"station_id": "s1", "parameter": "pm25", "value": 80.0, "unit": "ug/m3", "observation_time": "2026-12-05T10:00:00Z", "latitude": 12.9, "longitude": 77.5},  # anomaly for s1
        {"station_id": "s2", "parameter": "pm25", "value": 82.0, "unit": "ug/m3", "observation_time": "2026-12-05T10:00:00Z", "latitude": 13.0, "longitude": 77.6},  # normal for s2
    ]
    result = detect_air_quality_anomalies(historical_data=historical, current_data=current)
    assert result["summary"]["total_evaluated"] == 2
    # s1: 80 is way above its baseline (~20) -> anomaly
    # s2: 82 is within its baseline (~80) -> normal
    s1_result = [a for a in result["anomalies"] if a["station_id"] == "s1"][0]
    s2_result = [a for a in result["anomalies"] if a["station_id"] == "s2"][0]
    assert s1_result["status"] == "anomaly"
    assert s2_result["status"] == "normal"


def test_missing_measurements_handling():
    """Test that missing values in current data are handled (dropped)."""
    historical = [
        {"station_id": "s1", "parameter": "pm25", "value": 30 + i, "unit": "ug/m3", "observation_time": f"2026-12-04T{10+i}:00:00Z", "latitude": 12.9, "longitude": 77.5}
        for i in range(10)
    ]
    current = [
        {"station_id": "s1", "parameter": "pm25", "value": 35.0, "unit": "ug/m3", "observation_time": "2026-12-05T10:00:00Z", "latitude": 12.9, "longitude": 77.5},
        {"station_id": "s1", "parameter": "pm25", "value": None, "unit": "ug/m3", "observation_time": "2026-12-05T11:00:00Z", "latitude": 12.9, "longitude": 77.5},  # missing value
    ]
    result = detect_air_quality_anomalies(historical_data=historical, current_data=current)
    # None value should be filtered out
    assert result["summary"]["total_evaluated"] == 1


def test_anomaly_score_format():
    """Test anomaly score is numeric and within expected range."""
    historical = [
        {"station_id": "s1", "parameter": "pm25", "value": 30 + i, "unit": "ug/m3", "observation_time": f"2026-12-04T{10+i}:00:00Z", "latitude": 12.9, "longitude": 77.5}
        for i in range(10)
    ]
    current = [
        {"station_id": "s1", "parameter": "pm25", "value": 200.0, "unit": "ug/m3", "observation_time": "2026-12-05T10:00:00Z", "latitude": 12.9, "longitude": 77.5},
    ]
    result = detect_air_quality_anomalies(historical_data=historical, current_data=current)
    assert len(result["anomalies"]) == 1
    score = result["anomalies"][0]["anomaly_score"]
    assert isinstance(score, float)
    # For Isolation Forest, score can be any float; just check it's a number
    assert not np.isnan(score)


def test_explanation_field_present():
    """Test that human-readable explanation is generated for each result."""
    historical = [
        {"station_id": "s1", "parameter": "pm25", "value": 30 + i, "unit": "ug/m3", "observation_time": f"2026-12-04T{10+i}:00:00Z", "latitude": 12.9, "longitude": 77.5}
        for i in range(10)
    ]
    current = [
        {"station_id": "s1", "parameter": "pm25", "value": 35.0, "unit": "ug/m3", "observation_time": "2026-12-05T10:00:00Z", "latitude": 12.9, "longitude": 77.5},
    ]
    result = detect_air_quality_anomalies(historical_data=historical, current_data=current)
    assert "explanation" in result["anomalies"][0]
    assert isinstance(result["anomalies"][0]["explanation"], str)
    assert len(result["anomalies"][0]["explanation"]) > 0

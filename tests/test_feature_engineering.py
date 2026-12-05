"""
Unit tests for Module C: Feature Engineering.
"""

import pytest
import numpy as np
import pandas as pd
from backend.app.ml.feature_engineering import (
    validate_and_clean_aq_data,
    extract_time_features,
    calculate_station_baselines,
    prepare_feature_matrix,
    normalize_parameter
)


def test_normalize_parameter():
    """Test parameter normalization."""
    assert normalize_parameter("PM2.5") == "pm25"
    assert normalize_parameter("pm25") == "pm25"
    assert normalize_parameter("PM10") == "pm10"
    assert normalize_parameter("pm10") == "pm10"
    assert normalize_parameter("unknown") == "unknown"
    assert normalize_parameter(None) == "unknown"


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


def test_extract_time_features():
    """Test time feature extraction."""
    df = pd.DataFrame({
        "observation_time": pd.to_datetime(["2026-12-05T10:00:00Z", "2026-12-05T15:30:00Z", "2026-12-06T08:00:00Z"]),
        "value": [50.0, 60.0, 70.0]
    })
    df_feat = extract_time_features(df)
    assert "hour" in df_feat.columns
    assert "day_of_week" in df_feat.columns
    assert "is_weekend" in df_feat.columns
    assert df_feat["hour"].tolist() == [10, 15, 8]


def test_calculate_station_baselines():
    """Test station-specific baseline calculation."""
    df = pd.DataFrame({
        "station_id": ["s1", "s1", "s1", "s2", "s2"],
        "parameter": ["pm25", "pm25", "pm25", "pm25", "pm25"],
        "value": [30.0, 32.0, 28.0, 80.0, 85.0],
        "observation_time": pd.to_datetime(["2026-12-04T10:00:00Z"] * 5)
    })
    baselines = calculate_station_baselines(df)
    assert ("s1", "pm25") in baselines
    assert ("s2", "pm25") in baselines
    assert baselines[("s1", "pm25")]["mean"] == 30.0
    assert baselines[("s2", "pm25")]["mean"] == 82.5
    assert baselines[("s1", "pm25")]["count"] == 3
    assert baselines[("s2", "pm25")]["count"] == 2


def test_prepare_feature_matrix():
    """Test feature matrix preparation."""
    df = pd.DataFrame({
        "station_id": ["s1", "s1", "s1"],
        "parameter": ["pm25", "pm25", "pm25"],
        "value": [30.0, 32.0, 28.0],
        "observation_time": pd.to_datetime(["2026-12-04T10:00:00Z", "2026-12-04T11:00:00Z", "2026-12-04T12:00:00Z"])
    })
    baselines = {("s1", "pm25"): {"mean": 30.0, "std": 2.0, "median": 30.0, "q25": 29.0, "q75": 31.0, "min": 28.0, "max": 32.0, "count": 3}}
    X, cols = prepare_feature_matrix(df, baselines=baselines)
    assert X.shape == (3, 6)
    assert cols == ["value", "hour", "day_of_week", "baseline_diff", "baseline_zscore", "baseline_ratio"]
    # Check baseline_diff = value - 30
    assert np.allclose(X[:, 3], [0.0, 2.0, -2.0])
    # Check baseline_zscore = (value - 30) / 2
    assert np.allclose(X[:, 4], [0.0, 1.0, -1.0])
    # Check baseline_ratio = value / 30
    assert np.allclose(X[:, 5], [1.0, 32/30, 28/30])


def test_prepare_feature_matrix_missing_baseline():
    """Test feature matrix with missing station baseline falls back gracefully."""
    df = pd.DataFrame({
        "station_id": ["s1", "s2"],
        "parameter": ["pm25", "pm25"],
        "value": [30.0, 80.0],
        "observation_time": pd.to_datetime(["2026-12-04T10:00:00Z", "2026-12-04T11:00:00Z"])
    })
    baselines = {("s1", "pm25"): {"mean": 30.0, "std": 2.0, "median": 30.0, "q25": 29.0, "q75": 31.0, "min": 28.0, "max": 32.0, "count": 3}}
    # s2 not in baselines
    X, cols = prepare_feature_matrix(df, baselines=baselines)
    assert X.shape == (2, 6)
    # s1 has proper baseline
    assert X[0, 3] == 0.0  # baseline_diff
    # s2 falls back to 0 diff
    assert X[1, 3] == 0.0


def test_empty_dataframe():
    """Test empty DataFrame handling."""
    df = pd.DataFrame(columns=["station_id", "parameter", "value", "observation_time"])
    X, cols = prepare_feature_matrix(df)
    assert X.shape == (0, 6)
    assert cols == ["value", "hour", "day_of_week", "baseline_diff", "baseline_zscore", "baseline_ratio"]


def test_no_observation_time():
    """Test feature extraction when observation_time is missing."""
    df = pd.DataFrame({
        "station_id": ["s1"],
        "parameter": ["pm25"],
        "value": [50.0]
    })
    df_feat = extract_time_features(df)
    assert df_feat["hour"].iloc[0] == 12  # default
    assert df_feat["day_of_week"].iloc[0] == 0  # default
    assert df_feat["is_weekend"].iloc[0] == 0  # default


def test_calculate_baselines_empty():
    """Test baseline calculation on empty DataFrame."""
    df = pd.DataFrame(columns=["station_id", "parameter", "value"])
    baselines = calculate_station_baselines(df)
    assert baselines == {}


def test_feature_matrix_no_nan():
    """Test that feature matrix has no NaN values."""
    df = pd.DataFrame({
        "station_id": ["s1", "s1"],
        "parameter": ["pm25", "pm25"],
        "value": [30.0, 32.0],
        "observation_time": pd.to_datetime(["2026-12-04T10:00:00Z", "2026-12-04T11:00:00Z"])
    })
    baselines = {("s1", "pm25"): {"mean": 30.0, "std": 2.0, "median": 30.0, "q25": 29.0, "q75": 31.0, "min": 28.0, "max": 32.0, "count": 2}}
    X, _ = prepare_feature_matrix(df, baselines=baselines)
    assert not np.any(np.isnan(X))


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

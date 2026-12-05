"""
SmokeTrace AI ML Package Init.

Exposes primary entry points for fire clustering, air quality anomaly detection,
model training/loading, and the unified ML pipeline interface.
"""

from backend.app.ml.fire_clustering import detect_fire_clusters, validate_fire_data
from backend.app.ml.aq_anomaly_detection import detect_air_quality_anomalies
from backend.app.ml.feature_engineering import (
    validate_and_clean_aq_data,
    extract_time_features,
    calculate_station_baselines,
    prepare_feature_matrix,
    normalize_parameter
)
from backend.app.ml.model_training import train_isolation_forest
from backend.app.ml.model_loader import load_trained_model
from backend.app.ml.ml_pipeline import run_ml_pipeline

__all__ = [
    "detect_fire_clusters",
    "validate_fire_data",
    "detect_air_quality_anomalies",
    "validate_and_clean_aq_data",
    "extract_time_features",
    "calculate_station_baselines",
    "prepare_feature_matrix",
    "normalize_parameter",
    "train_isolation_forest",
    "load_trained_model",
    "run_ml_pipeline",
]

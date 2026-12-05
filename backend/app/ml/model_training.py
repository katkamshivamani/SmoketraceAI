"""
Module D: Model Training and Persistence for Isolation Forest Anomaly Detector.

Fits an Isolation Forest model on historical air-quality observations (separately per pollutant parameter or overall),
saves model bundle to disk using Joblib, and includes baseline metadata.
"""

import os
import logging
from typing import Any, Dict, List, Optional, Union
import joblib
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

from backend.app.ml.feature_engineering import (
    validate_and_clean_aq_data,
    calculate_station_baselines,
    prepare_feature_matrix,
    normalize_parameter
)

logger = logging.getLogger(__name__)

DEFAULT_MODEL_DIR = "models"
MIN_HISTORICAL_SAMPLES = 5  # minimum samples required to train a meaningful Isolation Forest


def train_isolation_forest(
    historical_data: Union[List[Dict[str, Any]], pd.DataFrame],
    parameter: str = "pm25",
    model_dir: str = DEFAULT_MODEL_DIR,
    contamination: Union[float, str] = 0.05,
    n_estimators: int = 100,
    random_state: int = 42
) -> Dict[str, Any]:
    """
    Train Isolation Forest model on historical air quality measurements for a given parameter.

    Parameters
    ----------
    historical_data : list of dicts or pd.DataFrame
        Historical air quality records.
    parameter : str, default "pm25"
        Target pollutant parameter ('pm25' or 'pm10').
    model_dir : str, default "models"
        Directory path to save trained model artifacts.
    contamination : float or 'auto', default 0.05
        Expected proportion of outliers in the data.
    n_estimators : int, default 100
        Number of trees in the Isolation Forest ensemble.
    random_state : int, default 42
        Random seed for reproducibility.

    Returns
    -------
    dict
        Training summary metadata including model_path, status, sample_count, baselines.
    """
    param_norm = normalize_parameter(parameter)
    cleaned_df = validate_and_clean_aq_data(historical_data)

    if not cleaned_df.empty:
        param_df = cleaned_df[cleaned_df["parameter"] == param_norm].copy()
    else:
        param_df = pd.DataFrame()

    if len(param_df) < MIN_HISTORICAL_SAMPLES:
        logger.warning(
            f"Insufficient historical data for parameter '{param_norm}' "
            f"({len(param_df)} samples found, minimum {MIN_HISTORICAL_SAMPLES} required). "
            f"Model training skipped."
        )
        return {
            "status": "skipped",
            "reason": f"Insufficient historical records ({len(param_df)} < {MIN_HISTORICAL_SAMPLES})",
            "parameter": param_norm,
            "sample_count": len(param_df),
            "model_path": None
        }

    # Calculate station-specific baselines
    baselines = calculate_station_baselines(param_df)

    # Feature engineering
    X, feature_names = prepare_feature_matrix(param_df, baselines=baselines)

    # Scale features
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    # Fit Isolation Forest
    iso_forest = IsolationForest(
        contamination=contamination,
        n_estimators=n_estimators,
        random_state=random_state
    )
    iso_forest.fit(X_scaled)

    # Construct model bundle object
    model_bundle = {
        "model": iso_forest,
        "scaler": scaler,
        "feature_names": feature_names,
        "baselines": baselines,
        "parameter": param_norm,
        "sample_count": len(param_df),
        "contamination": contamination,
        "n_estimators": n_estimators,
        "random_state": random_state
    }

    # Ensure model directory exists
    os.makedirs(model_dir, exist_ok=True)
    file_path = os.path.join(model_dir, f"isolation_forest_{param_norm}.joblib")

    joblib.dump(model_bundle, file_path)
    logger.info(f"Successfully trained and saved Isolation Forest model for '{param_norm}' to {file_path}")

    return {
        "status": "success",
        "parameter": param_norm,
        "sample_count": len(param_df),
        "model_path": file_path,
        "feature_names": feature_names,
        "baselines_count": len(baselines)
    }

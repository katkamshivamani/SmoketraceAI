"""
Module D: Model Loader for Isolation Forest Anomaly Detection.

Loads fitted model bundles (model, scaler, baselines, feature list) from disk safely.
Handles missing model files gracefully, enabling fallback logic when required.
"""

import os
import logging
from typing import Any, Dict, Optional
import joblib

from backend.app.ml.feature_engineering import normalize_parameter

logger = logging.getLogger(__name__)

DEFAULT_MODEL_DIR = "models"


def load_trained_model(
    parameter: str = "pm25",
    model_dir: str = DEFAULT_MODEL_DIR
) -> Optional[Dict[str, Any]]:
    """
    Load saved Isolation Forest model bundle for the specified parameter.

    Parameters
    ----------
    parameter : str, default "pm25"
        Target pollutant parameter ('pm25' or 'pm10').
    model_dir : str, default "models"
        Directory where model joblib files are stored.

    Returns
    -------
    dict or None
        Dictionary containing 'model', 'scaler', 'feature_names', 'baselines' if found; None otherwise.
    """
    param_norm = normalize_parameter(parameter)
    file_path = os.path.join(model_dir, f"isolation_forest_{param_norm}.joblib")

    if not os.path.exists(file_path):
        logger.info(f"No trained model found at '{file_path}'. Model loader returning None (fallback will be used).")
        return None

    try:
        model_bundle = joblib.load(file_path)
        if not isinstance(model_bundle, dict) or "model" not in model_bundle:
            logger.warning(f"Invalid model artifact loaded from '{file_path}'. Expected dict with 'model' key.")
            return None
        logger.info(f"Loaded trained Isolation Forest model for '{param_norm}' from {file_path}")
        return model_bundle
    except Exception as e:
        logger.error(f"Failed to load model file '{file_path}': {e}")
        return None

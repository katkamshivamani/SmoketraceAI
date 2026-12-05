"""
Module E: ML Pipeline Integration for SmokeTrace AI.

Provides a unified interface for Person 3 (Geospatial Risk Engine / Backend Integration)
combining fire hotspot clustering and air-quality anomaly detection into a single, clean,
JSON-serializable output structure.
"""

from datetime import datetime, timezone
import logging
from typing import Any, Dict, List, Optional, Union
import pandas as pd

from backend.app.ml.fire_clustering import detect_fire_clusters
from backend.app.ml.aq_anomaly_detection import detect_air_quality_anomalies

logger = logging.getLogger(__name__)


def run_ml_pipeline(
    fire_data: Optional[Union[List[Dict[str, Any]], pd.DataFrame]] = None,
    historical_aq_data: Optional[Union[List[Dict[str, Any]], pd.DataFrame]] = None,
    current_aq_data: Optional[Union[List[Dict[str, Any]], pd.DataFrame]] = None,
    eps_km: float = 2.0,
    min_samples: int = 3,
    model_dir: str = "models"
) -> Dict[str, Any]:
    """
    Execute complete ML Pipeline combining Fire Hotspot Clustering and AQ Anomaly Detection.

    Parameters
    ----------
    fire_data : list of dicts or pd.DataFrame, optional
        Raw or ingested fire detections (NASA FIRMS schema).
    historical_aq_data : list of dicts or pd.DataFrame, optional
        Historical air quality records used for baselines / training context.
    current_aq_data : list of dicts or pd.DataFrame, optional
        Current air quality observations to evaluate for anomalies.
    eps_km : float, default 2.0
        DBSCAN radius in kilometers for fire clustering.
    min_samples : int, default 3
        DBSCAN minimum samples per core point.
    model_dir : str, default "models"
        Directory containing saved model artifacts.

    Returns
    -------
    dict
        Structured, JSON-serializable pipeline output object containing:
        - status: "success" or "warning"
        - timestamp: ISO 8601 UTC timestamp of execution
        - fire_clustering: Output from detect_fire_clusters
        - air_quality_anomalies: Output from detect_air_quality_anomalies
        - data_quality_notes: Informational notes regarding missing or insufficient datasets.
    """
    logger.info("Executing SmokeTrace AI ML Pipeline...")
    data_quality_notes = []

    # 1. Run Fire Hotspot Clustering (Module A)
    if fire_data is None or (isinstance(fire_data, (list, pd.DataFrame)) and len(fire_data) == 0):
        data_quality_notes.append("No fire detection records provided; clustering returned empty.")
        fire_input = []
    else:
        fire_input = fire_data

    try:
        fire_clustering_output = detect_fire_clusters(
            fire_data=fire_input,
            eps_km=eps_km,
            min_samples=min_samples
        )
    except Exception as e:
        logger.error(f"Error during fire clustering execution: {e}")
        fire_clustering_output = {
            "clusters": [],
            "detections": [],
            "summary": {"error": str(e), "total_detections": 0, "cluster_count": 0}
        }
        data_quality_notes.append(f"Fire clustering error: {str(e)}")

    # 2. Run Air Quality Anomaly Detection (Module B)
    if (historical_aq_data is None or len(historical_aq_data) == 0) and (current_aq_data is None or len(current_aq_data) == 0):
        data_quality_notes.append("No air quality measurements provided; anomaly detection returned empty.")

    try:
        aq_anomalies_output = detect_air_quality_anomalies(
            historical_data=historical_aq_data,
            current_data=current_aq_data,
            model_dir=model_dir
        )
    except Exception as e:
        logger.error(f"Error during air quality anomaly detection: {e}")
        aq_anomalies_output = {
            "anomalies": [],
            "summary": {"error": str(e), "total_evaluated": 0, "anomaly_count": 0}
        }
        data_quality_notes.append(f"Air quality anomaly detection error: {str(e)}")

    status = "warning" if data_quality_notes else "success"

    return {
        "status": status,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "fire_clustering": fire_clustering_output,
        "air_quality_anomalies": aq_anomalies_output,
        "data_quality_notes": data_quality_notes
    }

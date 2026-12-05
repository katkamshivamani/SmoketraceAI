"""
Module A: Fire Hotspot Clustering using DBSCAN and Haversine Distance.

This module groups geographically nearby fire detections (e.g. NASA FIRMS) into
fire hotspot clusters using density-based spatial clustering (DBSCAN) with
a spherical Haversine distance metric.
"""

import logging
from typing import Any, Dict, List, Union
import numpy as np
import pandas as pd
from sklearn.cluster import DBSCAN

# Setup module logging
logger = logging.getLogger(__name__)

EARTH_RADIUS_KM = 6371.0088


def _to_python_type(val: Any) -> Any:
    """Helper to ensure values are JSON serializable standard Python types."""
    if pd.isna(val) or val is None:
        return None
    if isinstance(val, (np.integer, int)):
        return int(val)
    if isinstance(val, (np.floating, float)):
        return float(val)
    if isinstance(val, (np.bool_, bool)):
        return bool(val)
    if isinstance(val, pd.Timestamp):
        return val.isoformat()
    return str(val) if not isinstance(val, (dict, list)) else val


def validate_fire_data(fire_data: Union[List[Dict[str, Any]], pd.DataFrame]) -> pd.DataFrame:
    """
    Validate and clean incoming fire detection data.

    Required columns: latitude, longitude.
    Optional columns: observation_time, frp, confidence, source.

    Returns a pandas DataFrame with valid coordinates.
    """
    if isinstance(fire_data, list):
        if not fire_data:
            return pd.DataFrame(columns=["latitude", "longitude", "observation_time", "frp", "confidence", "source"])
        df = pd.DataFrame(fire_data)
    elif isinstance(fire_data, pd.DataFrame):
        df = fire_data.copy()
    else:
        raise ValueError("fire_data must be a list of dicts or a pandas DataFrame")

    if df.empty:
        return df

    # Check for required coordinate columns
    if "latitude" not in df.columns or "longitude" not in df.columns:
        raise ValueError("Fire detection records must contain 'latitude' and 'longitude' fields.")

    # Convert coordinates to numeric, coercion invalid to NaN
    df["latitude"] = pd.to_numeric(df["latitude"], errors="coerce")
    df["longitude"] = pd.to_numeric(df["longitude"], errors="coerce")

    # Filter invalid coordinates
    valid_coords = (
        df["latitude"].notna()
        & df["longitude"].notna()
        & (df["latitude"] >= -90.0)
        & (df["latitude"] <= 90.0)
        & (df["longitude"] >= -180.0)
        & (df["longitude"] <= 180.0)
    )

    invalid_count = (~valid_coords).sum()
    if invalid_count > 0:
        logger.warning(f"Discarding {invalid_count} fire records with invalid or missing latitude/longitude.")

    valid_df = df[valid_coords].copy()

    # Ensure frp column is numeric if present
    if "frp" in valid_df.columns:
        valid_df["frp"] = pd.to_numeric(valid_df["frp"], errors="coerce")
    else:
        valid_df["frp"] = np.nan

    # Ensure observation_time is parsed if present
    if "observation_time" in valid_df.columns:
        valid_df["observation_time"] = pd.to_datetime(valid_df["observation_time"], errors="coerce")

    return valid_df


def detect_fire_clusters(
    fire_data: Union[List[Dict[str, Any]], pd.DataFrame],
    eps_km: float = 2.0,
    min_samples: int = 3
) -> Dict[str, Any]:
    """
    Detect fire hotspot clusters using DBSCAN with Haversine distance.

    Parameters
    ----------
    fire_data : list of dicts or pd.DataFrame
        Input fire detection records.
    eps_km : float, default 2.0
        Maximum distance between two samples for one to be considered as in the neighborhood of the other (in km).
    min_samples : int, default 3
        The number of samples in a neighborhood for a point to be considered as a core point.

    Returns
    -------
    dict
        - "clusters": List of cluster metadata dicts.
        - "detections": List of original fire detection records with assigned 'cluster_id'.
        - "summary": Summary statistics of the clustering operation.
    """
    if eps_km <= 0:
        raise ValueError("eps_km must be greater than 0")
    if min_samples < 1:
        raise ValueError("min_samples must be at least 1")

    # Step 1: Validate input
    df = validate_fire_data(fire_data)

    if df.empty:
        logger.info("Empty fire dataset provided to detect_fire_clusters.")
        return {
            "clusters": [],
            "detections": [],
            "summary": {
                "total_detections": 0,
                "clustered_detections": 0,
                "noise_detections": 0,
                "cluster_count": 0,
                "eps_km": float(eps_km),
                "min_samples": int(min_samples)
            }
        }

    # Step 2: Convert lat/lon to radians for sklearn Haversine DBSCAN
    coords_rad = np.radians(df[["latitude", "longitude"]].values)
    eps_rad = eps_km / EARTH_RADIUS_KM

    # Step 3: Run DBSCAN
    db = DBSCAN(eps=eps_rad, min_samples=min_samples, metric="haversine")
    labels = db.fit_predict(coords_rad)

    df["cluster_id"] = labels

    # Step 4: Calculate cluster summary statistics
    clusters_list = []
    unique_labels = sorted(set(labels))

    for cid in unique_labels:
        if cid == -1:
            continue  # Noise points are retained in detections with cluster_id = -1, but not reported as a hotspot cluster

        c_df = df[df["cluster_id"] == cid]
        det_count = len(c_df)

        centroid_lat = float(c_df["latitude"].mean())
        centroid_lon = float(c_df["longitude"].mean())

        # Calculate FRP stats if FRP data is present
        frp_vals = c_df["frp"].dropna()
        if not frp_vals.empty:
            avg_frp = float(frp_vals.mean())
            max_frp = float(frp_vals.max())
        else:
            avg_frp = None
            max_frp = None

        # Time range calculation
        time_vals = c_df["observation_time"].dropna() if "observation_time" in c_df.columns else pd.Series([], dtype=object)
        if not time_vals.empty:
            first_obs = time_vals.min().isoformat()
            last_obs = time_vals.max().isoformat()
        else:
            first_obs = None
            last_obs = None

        clusters_list.append({
            "cluster_id": int(cid),
            "detection_count": int(det_count),
            "centroid_latitude": round(centroid_lat, 6),
            "centroid_longitude": round(centroid_lon, 6),
            "average_frp": round(avg_frp, 2) if avg_frp is not None else None,
            "maximum_frp": round(max_frp, 2) if max_frp is not None else None,
            "first_observation_time": first_obs,
            "last_observation_time": last_obs
        })

    # Prepare detections list with Python types
    detections_list = []
    for _, row in df.iterrows():
        record = {}
        for col in df.columns:
            val = row[col]
            if col == "cluster_id":
                record["cluster_id"] = int(val)
            elif col == "observation_time":
                record["observation_time"] = val.isoformat() if pd.notna(val) else None
            elif col in ("latitude", "longitude"):
                record[col] = float(val)
            elif col == "frp":
                record[col] = float(val) if pd.notna(val) else None
            else:
                record[col] = _to_python_type(val)
        detections_list.append(record)

    noise_count = int((df["cluster_id"] == -1).sum())
    clustered_count = int((df["cluster_id"] >= 0).sum())

    return {
        "clusters": clusters_list,
        "detections": detections_list,
        "summary": {
            "total_detections": len(df),
            "clustered_detections": clustered_count,
            "noise_detections": noise_count,
            "cluster_count": len(clusters_list),
            "eps_km": float(eps_km),
            "min_samples": int(min_samples)
        }
    }

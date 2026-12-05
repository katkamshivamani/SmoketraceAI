"""Fallback implementations for clustering and anomaly detection.

Used when Person 2 modules are not available.
"""
from __future__ import annotations

import logging
import warnings
from typing import Any

import numpy as np
import pandas as pd
from sklearn.cluster import DBSCAN
from sklearn.preprocessing import StandardScaler

from app.schemas import FireDetection, FireCluster, AnomalyRecord, AirQualityRecord
from app.core.geo import haversine_km

logger = logging.getLogger(__name__)


def fallback_cluster_fires(detections: list[FireDetection]) -> tuple[list[FireCluster], list[str]]:
    """Fallback DBSCAN clustering for fire detections.
    
    Uses scikit-learn DBSCAN with haversine metric on radians.
    Drops low-confidence VIIRS detections and MODIS confidence < 30.
    
    Returns:
        Tuple of (clusters, warnings)
    """
    if not detections:
        return [], []
    
    warnings_list = []
    warnings_list.append("Using fallback DBSCAN clustering (Person 2 module not found).")
    
    # Filter detections by confidence
    filtered = []
    for d in detections:
        conf = d.confidence
        if conf is None:
            filtered.append(d)
        elif isinstance(conf, str):
            conf_lower = conf.lower()
            # Drop VIIRS low confidence ("l", "low")
            if conf_lower in ("l", "low"):
                continue
            # Keep MODIS numeric confidence >= 30
            try:
                conf_val = float(conf)
                if conf_val < 30:
                    continue
            except ValueError:
                pass
            filtered.append(d)
        else:
            filtered.append(d)
    
    if len(filtered) < 2:
        warnings_list.append(f"Insufficient detections after confidence filtering ({len(filtered)} < 2)")
        return [], warnings_list
    
    # Prepare coordinates in radians for haversine metric
    coords = np.array([
        [np.radians(d.latitude), np.radians(d.longitude)]
        for d in filtered
    ])
    
    # DBSCAN with haversine metric
    # eps = 2 km / Earth radius in km
    eps_rad = 2.0 / 6371.0088
    dbscan = DBSCAN(
        eps=eps_rad,
        min_samples=2,
        metric="haversine",
        algorithm="ball_tree",
    )
    
    try:
        labels = dbscan.fit_predict(coords)
    except Exception as e:
        warnings_list.append(f"DBSCAN failed: {e}")
        return [], warnings_list
    
    # Group by cluster label (ignore -1 noise)
    clusters_dict: dict[int, list[FireDetection]] = {}
    for label, detection in zip(labels, filtered):
        if label == -1:
            continue
        clusters_dict.setdefault(label, []).append(detection)
    
    if not clusters_dict:
        warnings_list.append("No clusters found (all points classified as noise)")
        return [], warnings_list
    
    # Build cluster records
    clusters = []
    for label, members in clusters_dict.items():
        if len(members) < 2:
            continue
        
        # Centroid = mean lat/lon
        centroid_lat = np.mean([d.latitude for d in members])
        centroid_lon = np.mean([d.longitude for d in members])
        
        # FRP stats
        frps = [d.frp for d in members if d.frp is not None]
        total_frp = sum(frps) if frps else None
        max_frp = max(frps) if frps else None
        
        # Time range
        times = [d.observation_time for d in members]
        first_time = min(times) if times else None
        last_time = max(times) if times else None
        
        # Radius = max haversine distance from centroid to member
        radius_km = 0.0
        for d in members:
            dist = haversine_km(centroid_lat, centroid_lon, d.latitude, d.longitude)
            radius_km = max(radius_km, dist)
        
        # Points for reference
        points = [
            {"latitude": d.latitude, "longitude": d.longitude, "frp": d.frp}
            for d in members
        ]
        
        clusters.append(FireCluster(
            cluster_id=f"c{label}",
            centroid_lat=centroid_lat,
            centroid_lon=centroid_lon,
            detection_count=len(members),
            total_frp=total_frp,
            max_frp=max_frp,
            first_observation_time=first_time,
            last_observation_time=last_time,
            radius_km=radius_km,
            points=points,
        ))
    
    # Sort by total_frp desc (or detection_count)
    clusters.sort(key=lambda c: (c.total_frp or 0, c.detection_count), reverse=True)
    
    warnings_list.append(f"Fallback clustering produced {len(clusters)} clusters from {len(filtered)} detections")
    
    return clusters, warnings_list


def fallback_detect_anomalies(readings: list[AirQualityRecord]) -> tuple[list[AnomalyRecord], list[str]]:
    """Fallback anomaly detection using threshold + robust z-score.
    
    NOT Isolation Forest - transparent threshold-based method.
    
    For PM2.5: anomaly if value >= 60 µg/m³ (India 24h NAAQS) OR robust z-score >= 3
    For PM10: anomaly if value >= 100 µg/m³ OR robust z-score >= 3
    
    anomaly_score = clip(value / (2 * threshold), 0, 1)
    method = "fallback_threshold"
    
    Returns:
        Tuple of (anomalies, warnings)
    """
    if not readings:
        return [], []
    
    warnings_list = []
    warnings_list.append("Anomaly detection fallback in use (Person 2 module not found).")
    
    # Thresholds (µg/m³)
    THRESHOLDS = {
        "pm25": 60.0,   # India 24h NAAQS
        "pm10": 100.0,  # India 24h NAAQS
    }
    
    # Group by parameter for robust z-score
    by_param: dict[str, list[AirQualityRecord]] = {}
    for r in readings:
        by_param.setdefault(r.parameter, []).append(r)
    
    anomalies = []
    
    for param, param_readings in by_param.items():
        threshold = THRESHOLDS.get(param)
        if threshold is None:
            # No threshold defined, skip anomaly detection for this parameter
            for r in param_readings:
                anomalies.append(AnomalyRecord(
                    station_id=r.station_id,
                    parameter=r.parameter,
                    value=r.value,
                    observation_time=r.observation_time,
                    is_anomaly=None,
                    anomaly_score=None,
                    method="fallback_threshold",
                ))
            continue
        
        # Compute robust z-score (median/MAD)
        values = np.array([r.value for r in param_readings])
        median = np.median(values)
        mad = np.median(np.abs(values - median))
        
        # Avoid division by zero
        if mad == 0:
            mad = 1e-6
        
        robust_z = np.abs(values - median) / (1.4826 * mad)  # 1.4826 for normal consistency
        
        for reading, z_score in zip(param_readings, robust_z):
            # Check threshold
            threshold_exceeded = reading.value >= threshold
            # Check robust z-score
            z_exceeded = z_score >= 3.0
            
            is_anomaly = threshold_exceeded or z_exceeded
            
            # anomaly_score = clip(value / (2 * threshold), 0, 1)
            if threshold > 0:
                anomaly_score = min(1.0, max(0.0, reading.value / (2.0 * threshold)))
            else:
                anomaly_score = 0.0
            
            anomalies.append(AnomalyRecord(
                station_id=reading.station_id,
                parameter=reading.parameter,
                value=reading.value,
                observation_time=reading.observation_time,
                is_anomaly=is_anomaly,
                anomaly_score=anomaly_score,
                method="fallback_threshold",
            ))
    
    anomaly_count = sum(1 for a in anomalies if a.is_anomaly)
    warnings_list.append(f"Fallback anomaly detection: {anomaly_count}/{len(anomalies)} readings flagged")
    
    return anomalies, warnings_list


def join_anomalies_to_readings(
    readings: list[AirQualityRecord],
    anomalies: list[AnomalyRecord]
) -> list[AirQualityRecord]:
    """Join anomaly info back to readings by station_id + parameter.
    
    If a reading has no matching anomaly record, is_anomaly = None (unknown).
    """
    # Build lookup: (station_id, parameter) -> anomaly
    anomaly_lookup: dict[tuple[str, str], AnomalyRecord] = {}
    for a in anomalies:
        anomaly_lookup[(a.station_id, a.parameter)] = a
    
    result = []
    for r in readings:
        key = (r.station_id, r.parameter)
        anomaly = anomaly_lookup.get(key)
        
        # Create new record with anomaly info
        new_reading = r.model_copy()
        if anomaly:
            new_reading.is_anomaly = anomaly.is_anomaly
            new_reading.anomaly_score = anomaly.anomaly_score
        else:
            # No anomaly record for this station/param = unknown
            new_reading.is_anomaly = None
            new_reading.anomaly_score = None
        
        result.append(new_reading)
    
    return result
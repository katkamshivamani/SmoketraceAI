"""
Unit tests for Module A: Fire Hotspot Clustering (DBSCAN & Haversine).
"""

import pytest
import numpy as np
import pandas as pd
from backend.app.ml.fire_clustering import detect_fire_clusters, validate_fire_data


def test_empty_fire_data():
    """Test handling of empty fire detection list or DataFrame."""
    result = detect_fire_clusters([])
    assert result["summary"]["total_detections"] == 0
    assert result["summary"]["cluster_count"] == 0
    assert result["clusters"] == []
    assert result["detections"] == []


def test_single_fire_detection():
    """Test single detection with min_samples=3 produces 1 noise point (-1) and 0 clusters."""
    single_fire = [{
        "latitude": 12.9716,
        "longitude": 77.5946,
        "observation_time": "2026-12-05T10:30:00Z",
        "frp": 15.2,
        "confidence": "nominal",
        "source": "NASA_FIRMS"
    }]
    result = detect_fire_clusters(single_fire, eps_km=2.0, min_samples=3)
    assert result["summary"]["total_detections"] == 1
    assert result["summary"]["cluster_count"] == 0
    assert result["summary"]["noise_detections"] == 1
    assert result["detections"][0]["cluster_id"] == -1


def test_multiple_nearby_fire_detections():
    """Test multiple closely located fire detections form a cluster."""
    # 4 fires within ~500 meters of each other in Bangalore
    nearby_fires = [
        {"latitude": 12.9716, "longitude": 77.5946, "frp": 12.0, "observation_time": "2026-12-05T10:00:00Z"},
        {"latitude": 12.9720, "longitude": 77.5950, "frp": 18.5, "observation_time": "2026-12-05T10:15:00Z"},
        {"latitude": 12.9712, "longitude": 77.5942, "frp": 14.1, "observation_time": "2026-12-05T10:30:00Z"},
        {"latitude": 12.9718, "longitude": 77.5948, "frp": 20.0, "observation_time": "2026-12-05T10:45:00Z"},
    ]
    result = detect_fire_clusters(nearby_fires, eps_km=2.0, min_samples=3)

    assert result["summary"]["total_detections"] == 4
    assert result["summary"]["cluster_count"] == 1
    assert result["summary"]["clustered_detections"] == 4
    assert result["summary"]["noise_detections"] == 0

    cluster = result["clusters"][0]
    assert cluster["cluster_id"] == 0
    assert cluster["detection_count"] == 4
    assert pytest.approx(cluster["centroid_latitude"], abs=1e-3) == 12.97165
    assert pytest.approx(cluster["centroid_longitude"], abs=1e-3) == 77.59465
    assert cluster["maximum_frp"] == 20.0
    assert cluster["average_frp"] == 16.15
    assert cluster["first_observation_time"].startswith("2026-12-05T10:00:00")
    assert cluster["last_observation_time"].startswith("2026-12-05T10:45:00")


def test_separated_fire_detections():
    """Test geographically distant fires form separate clusters or noise."""
    distant_fires = [
        # Group 1: Bangalore (3 points)
        {"latitude": 12.9716, "longitude": 77.5946, "frp": 10.0},
        {"latitude": 12.9720, "longitude": 77.5950, "frp": 12.0},
        {"latitude": 12.9712, "longitude": 77.5942, "frp": 15.0},
        # Group 2: Mysore (~140 km away, 3 points)
        {"latitude": 12.2958, "longitude": 76.6394, "frp": 30.0},
        {"latitude": 12.2960, "longitude": 76.6398, "frp": 32.0},
        {"latitude": 12.2955, "longitude": 76.6390, "frp": 28.0},
        # Isolated noise point in Chennai (~290 km away)
        {"latitude": 13.0827, "longitude": 80.2707, "frp": 50.0},
    ]

    result = detect_fire_clusters(distant_fires, eps_km=5.0, min_samples=3)
    assert result["summary"]["total_detections"] == 7
    assert result["summary"]["cluster_count"] == 2
    assert result["summary"]["noise_detections"] == 1

    # Ensure the Chennai point has cluster_id = -1
    chennai_rec = [d for d in result["detections"] if abs(d["latitude"] - 13.0827) < 1e-4][0]
    assert chennai_rec["cluster_id"] == -1


def test_invalid_coordinates_and_missing_frp():
    """Test handling of invalid coordinates and missing optional FRP fields."""
    mixed_data = [
        {"latitude": 12.9716, "longitude": 77.5946, "frp": None},
        {"latitude": 12.9720, "longitude": 77.5950, "frp": 15.0},
        {"latitude": 12.9712, "longitude": 77.5942},  # frp missing
        {"latitude": 150.0, "longitude": 77.5942},    # invalid latitude (>90)
        {"latitude": "invalid", "longitude": 77.5942} # non-numeric lat
    ]

    result = detect_fire_clusters(mixed_data, eps_km=2.0, min_samples=3)
    # The 2 invalid records should be logged and dropped safely
    assert result["summary"]["total_detections"] == 3
    assert result["summary"]["cluster_count"] == 1
    # Check FRP calculation handles missing FRP cleanly
    cluster = result["clusters"][0]
    assert cluster["average_frp"] == 15.0
    assert cluster["maximum_frp"] == 15.0

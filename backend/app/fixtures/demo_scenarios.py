"""Synthetic demo scenarios for SmokeTrace.

All data is clearly labelled as synthetic with source="DEMO_SYNTHETIC".
Timestamps are generated relative to now (UTC) so demo never looks stale.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from app.schemas import FireDetection, AirQualityRecord, WeatherRecord, FireCluster, AnomalyRecord
from app.core.geo import haversine_km, initial_bearing_deg, wind_toward_deg


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _iso_z(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _hours_ago(hours: float) -> str:
    return _iso_z(_now_utc() - timedelta(hours=hours))


def _minutes_ago(minutes: float) -> str:
    return _iso_z(_now_utc() - timedelta(minutes=minutes))


# --- Scenario coordinates ---

# Sonipat-Panipat belt cluster center
CLUSTER_CENTER = (29.0, 77.0)  # lat, lon

# Delhi station (SSE of cluster, ~15-25 km)
DELHI_STATION = (28.7, 77.2)

# Remote cluster (no coverage)
REMOTE_CLUSTER = (25.0, 85.0)  # Bihar, away from stations

# Second cluster for aligned scenario (with normal PM2.5)
SECOND_CLUSTER = (29.2, 76.8)  # Near first cluster
SECOND_STATION = (29.3, 76.9)  # Nearby station with normal PM2.5


def _verify_geometry():
    """Verify demo scenario geometry with actual calculations."""
    # Cluster to Delhi station
    dist = haversine_km(CLUSTER_CENTER[0], CLUSTER_CENTER[1], DELHI_STATION[0], DELHI_STATION[1])
    bearing = initial_bearing_deg(CLUSTER_CENTER[0], CLUSTER_CENTER[1], DELHI_STATION[0], DELHI_STATION[1])
    print(f"Cluster -> Delhi: {dist:.1f} km, bearing {bearing:.1f}°")
    
    # Wind from 340° (NNW) -> travels toward 160° (SSE)
    wind_from = 340.0
    wind_toward = wind_toward_deg(wind_from)
    print(f"Wind from {wind_from}° -> travels toward {wind_toward}°")
    
    angle_diff = abs(bearing - wind_toward) % 360
    angle_diff = min(angle_diff, 360 - angle_diff)
    print(f"Angular difference: {angle_diff:.1f}°")
    
    # Opposite wind: from 160° (SSE) -> travels toward 340° (NNW)
    wind_from_opp = 160.0
    wind_toward_opp = wind_toward_deg(wind_from_opp)
    print(f"Opposite wind from {wind_from_opp}° -> travels toward {wind_toward_opp}°")
    
    angle_diff_opp = abs(bearing - wind_toward_opp) % 360
    angle_diff_opp = min(angle_diff_opp, 360 - angle_diff_opp)
    print(f"Opposite angular difference: {angle_diff_opp:.1f}°")
    
    # Second cluster to second station
    dist2 = haversine_km(SECOND_CLUSTER[0], SECOND_CLUSTER[1], SECOND_STATION[0], SECOND_STATION[1])
    bearing2 = initial_bearing_deg(SECOND_CLUSTER[0], SECOND_CLUSTER[1], SECOND_STATION[0], SECOND_STATION[1])
    print(f"Second cluster -> station: {dist2:.1f} km, bearing {bearing2:.1f}°")


def get_aligned_scenario() -> dict[str, Any]:
    """Aligned scenario: cluster near Delhi, SSE station, wind from NNW.
    
    Expected: high priority incident.
    """
    now = _now_utc()
    
    # Fire detections clustered around (29.0, 77.0)
    fire_times = [
        now - timedelta(hours=2.5),
        now - timedelta(hours=2.0),
        now - timedelta(hours=1.5),
        now - timedelta(hours=1.0),
        now - timedelta(hours=0.5),
        now - timedelta(minutes=30),
        now - timedelta(minutes=15),
        now - timedelta(minutes=5),
    ]
    
    fires = []
    for i, t in enumerate(fire_times):
        # Small random offsets around cluster center
        import random
        lat = CLUSTER_CENTER[0] + random.uniform(-0.02, 0.02)
        lon = CLUSTER_CENTER[1] + random.uniform(-0.02, 0.02)
        fires.append(FireDetection(
            source="DEMO_SYNTHETIC",
            latitude=lat,
            longitude=lon,
            observation_time=_iso_z(t),
            frp=10.0 + random.uniform(0, 20),
            confidence="nominal",
        ))
    
    # Delhi station with high PM2.5 (~180), reading 0.5h after latest fire
    aq_time = now - timedelta(minutes=30)  # 0.5h after latest fire (5 min ago)
    aq = AirQualityRecord(
        source="DEMO_SYNTHETIC",
        station_id="DELHI_001",
        station_name="Delhi ITO",
        latitude=DELHI_STATION[0],
        longitude=DELHI_STATION[1],
        parameter="pm25",
        value=185.0,
        unit="ug/m3",
        observation_time=_iso_z(aq_time),
    )
    
    # Also PM10
    aq_pm10 = AirQualityRecord(
        source="DEMO_SYNTHETIC",
        station_id="DELHI_001",
        station_name="Delhi ITO",
        latitude=DELHI_STATION[0],
        longitude=DELHI_STATION[1],
        parameter="pm10",
        value=320.0,
        unit="ug/m3",
        observation_time=_iso_z(aq_time),
    )
    
    # Second cluster with normal PM2.5
    fires2 = []
    for i in range(4):
        t = now - timedelta(hours=1.0 + i * 0.2)
        lat = SECOND_CLUSTER[0] + random.uniform(-0.01, 0.01)
        lon = SECOND_CLUSTER[1] + random.uniform(-0.01, 0.01)
        fires2.append(FireDetection(
            source="DEMO_SYNTHETIC",
            latitude=lat,
            longitude=lon,
            observation_time=_iso_z(t),
            frp=8.0 + random.uniform(0, 10),
            confidence="nominal",
        ))
    
    aq2 = AirQualityRecord(
        source="DEMO_SYNTHETIC",
        station_id="DELHI_002",
        station_name="Delhi Anand Vihar",
        latitude=SECOND_STATION[0],
        longitude=SECOND_STATION[1],
        parameter="pm25",
        value=42.0,  # Normal
        unit="ug/m3",
        observation_time=_iso_z(now - timedelta(minutes=20)),
    )
    
    # Wind from 340° (NNW) at 14 km/h -> travels toward 160° (SSE)
    weather = WeatherRecord(
        source="DEMO_SYNTHETIC",
        latitude=CLUSTER_CENTER[0],
        longitude=CLUSTER_CENTER[1],
        wind_speed_10m=14.0,
        wind_direction_10m=340.0,  # FROM NNW
        observation_time=_iso_z(now - timedelta(minutes=10)),
    )
    
    return {
        "name": "aligned",
        "description": "Fire cluster with SSE station, wind from NNW -> aligned, high PM2.5",
        "fires": fires + fires2,
        "air_quality": [aq, aq_pm10, aq2],
        "weather": [weather],
        "expected_priority": "high",
    }


def get_opposite_wind_scenario() -> dict[str, Any]:
    """Opposite wind scenario: same geometry, wind from SSE (blows away from station).
    
    Expected: low/medium priority, not_aligned.
    """
    now = _now_utc()
    
    fire_times = [
        now - timedelta(hours=2.5),
        now - timedelta(hours=2.0),
        now - timedelta(hours=1.5),
        now - timedelta(hours=1.0),
        now - timedelta(hours=0.5),
        now - timedelta(minutes=30),
        now - timedelta(minutes=15),
        now - timedelta(minutes=5),
    ]
    
    fires = []
    for i, t in enumerate(fire_times):
        import random
        lat = CLUSTER_CENTER[0] + random.uniform(-0.02, 0.02)
        lon = CLUSTER_CENTER[1] + random.uniform(-0.02, 0.02)
        fires.append(FireDetection(
            source="DEMO_SYNTHETIC",
            latitude=lat,
            longitude=lon,
            observation_time=_iso_z(t),
            frp=10.0 + random.uniform(0, 20),
            confidence="nominal",
        ))
    
    aq_time = now - timedelta(minutes=30)
    aq = AirQualityRecord(
        source="DEMO_SYNTHETIC",
        station_id="DELHI_001",
        station_name="Delhi ITO",
        latitude=DELHI_STATION[0],
        longitude=DELHI_STATION[1],
        parameter="pm25",
        value=185.0,
        unit="ug/m3",
        observation_time=_iso_z(aq_time),
    )
    
    # Wind from 160° (SSE) at 14 km/h -> travels toward 340° (NNW), AWAY from station
    weather = WeatherRecord(
        source="DEMO_SYNTHETIC",
        latitude=CLUSTER_CENTER[0],
        longitude=CLUSTER_CENTER[1],
        wind_speed_10m=14.0,
        wind_direction_10m=160.0,  # FROM SSE
        observation_time=_iso_z(now - timedelta(minutes=10)),
    )
    
    return {
        "name": "opposite_wind",
        "description": "Same fire/station, wind from SSE -> blows away from station",
        "fires": fires,
        "air_quality": [aq],
        "weather": [weather],
        "expected_priority": "low",
    }


def get_no_coverage_scenario() -> dict[str, Any]:
    """No coverage scenario: cluster in remote area, no station within 75 km.
    
    Expected: insufficient_data priority.
    """
    now = _now_utc()
    
    fire_times = [
        now - timedelta(hours=2.0),
        now - timedelta(hours=1.5),
        now - timedelta(hours=1.0),
        now - timedelta(hours=0.5),
        now - timedelta(minutes=30),
    ]
    
    fires = []
    for i, t in enumerate(fire_times):
        import random
        lat = REMOTE_CLUSTER[0] + random.uniform(-0.02, 0.02)
        lon = REMOTE_CLUSTER[1] + random.uniform(-0.02, 0.02)
        fires.append(FireDetection(
            source="DEMO_SYNTHETIC",
            latitude=lat,
            longitude=lon,
            observation_time=_iso_z(t),
            frp=15.0 + random.uniform(0, 25),
            confidence="nominal",
        ))
    
    # No air quality stations nearby
    aq = []
    
    # Some wind (doesn't matter)
    weather = WeatherRecord(
        source="DEMO_SYNTHETIC",
        latitude=REMOTE_CLUSTER[0],
        longitude=REMOTE_CLUSTER[1],
        wind_speed_10m=10.0,
        wind_direction_10m=270.0,
        observation_time=_iso_z(now - timedelta(minutes=10)),
    )
    
    return {
        "name": "no_coverage",
        "description": "Remote cluster, no AQ station within 75 km",
        "fires": fires,
        "air_quality": aq,
        "weather": [weather],
        "expected_priority": "insufficient_data",
    }


def get_demo_scenario(name: str) -> dict[str, Any]:
    """Get demo scenario by name."""
    scenarios = {
        "aligned": get_aligned_scenario,
        "opposite_wind": get_opposite_wind_scenario,
        "no_coverage": get_no_coverage_scenario,
    }
    
    if name not in scenarios:
        raise ValueError(f"Unknown scenario: {name}. Available: {list(scenarios.keys())}")
    
    return scenarios[name]()


# Run geometry verification on import (only when run directly)
if __name__ == "__main__":
    _verify_geometry()
    
    # Print summary of all scenarios
    for name in ["aligned", "opposite_wind", "no_coverage"]:
        s = get_demo_scenario(name)
        print(f"\n=== {name} ===")
        print(f"Description: {s['description']}")
        print(f"Fires: {len(s['fires'])}")
        print(f"AQ readings: {len(s['air_quality'])}")
        print(f"Weather records: {len(s['weather'])}")
        print(f"Expected priority: {s['expected_priority']}")
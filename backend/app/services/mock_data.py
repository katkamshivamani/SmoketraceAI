"""
Mock data fixtures for offline development and demo mode.
Generates a realistic Bengaluru-region scenario with:
- Cluster of ~10 fire points near Doddaballapura (north of Bengaluru)
- One spiked PM2.5 station at Silk Board (Bengaluru central)
- Two normal PM2.5 stations nearby
- One missing/stale station
- Wind consistent with transport from fire cluster to spiked station
- 7 days of hourly synthetic station history for ML training
"""

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from app.config import settings
from app.schemas.observations import (
    AirQualityRecord,
    FetchResult,
    FireRecord,
    SourceMeta,
    WeatherRecord,
)


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _iso_utc(dt: datetime) -> str:
    return dt.isoformat().replace("+00:00", "Z")


def get_mock_fires(
    bbox: Tuple[float, float, float, float] = (68.0, 6.0, 98.0, 36.0),
    days: int = 1,
) -> FetchResult[FireRecord]:
    """Generate synthetic fire cluster ~25km north of Bengaluru city."""
    fetched_at = _now_utc()

    # Fire cluster coordinates (Doddaballapura / Bengaluru Rural area)
    base_lat, base_lon = 13.3, 77.5
    
    fire_points = [
        (base_lat + 0.02, base_lon + 0.01, 14.2, 85),
        (base_lat - 0.01, base_lon - 0.02, 18.7, 92),
        (base_lat + 0.03, base_lon + 0.03, 22.1, 78),
        (base_lat - 0.02, base_lon + 0.01, 9.5, 65),
        (base_lat + 0.01, base_lon - 0.03, 16.3, 88),
        (base_lat + 0.04, base_lon - 0.01, 11.8, 72),
        (base_lat - 0.03, base_lon + 0.02, 25.4, 95),
        (base_lat + 0.02, base_lon + 0.02, 13.6, 80),
        (base_lat - 0.01, base_lon - 0.01, 17.9, 90),
        (base_lat + 0.03, base_lon - 0.02, 20.2, 83),
    ]

    records: List[FireRecord] = []
    base_time = fetched_at - timedelta(hours=2)

    for i, (lat, lon, frp, conf_raw) in enumerate(fire_points):
        obs_time = base_time - timedelta(minutes=i * 15)
        conf_norm, _ = ("high" if conf_raw >= 80 else "nominal" if conf_raw >= 30 else "low"), conf_raw
        
        rec = FireRecord(
            source="NASA_FIRMS_VIIRS_NOAA20_NRT_MOCK",
            latitude=lat,
            longitude=lon,
            observation_time=obs_time,
            frp=frp,
            confidence=conf_norm,
            confidence_raw=conf_raw,
            satellite="NOAA-20",
            instrument="VIIRS",
            daynight="D",
            raw={
                "mock": True,
                "bright_ti4": 320 + i * 2,
                "scan": 0.4,
                "track": 0.4,
                "acq_date": obs_time.strftime("%Y-%m-%d"),
                "acq_time": obs_time.strftime("%H%M"),
            },
        )
        records.append(rec)

    obs_times = [r.observation_time for r in records]
    meta = SourceMeta(
        source="NASA_FIRMS_MOCK",
        fetched_at=fetched_at,
        status="mock",
        newest_observation_time=max(obs_times),
        age_minutes=round((fetched_at - max(obs_times)).total_seconds() / 60, 1),
        record_count=len(records),
        dropped_count=0,
        warnings=["SYNTHETIC DEMO DATA - Not real fire detections."],
        message=f"Generated {len(records)} synthetic fire points in a cluster near Bengaluru.",
    )
    return FetchResult[FireRecord](records=records, meta=meta)


def get_mock_air_quality(
    bbox: Tuple[float, float, float, float] = (68.0, 6.0, 98.0, 36.0),
) -> FetchResult[AirQualityRecord]:
    """Generate synthetic air quality readings around Bengaluru."""
    fetched_at = _now_utc()

    # Station definitions: (id, name, lat, lon, pm25_value, hours_ago)
    stations = [
        ("openaq-in-bengaluru-silkboard", "Bengaluru Silk Board CPCB", 12.9172, 77.6228, 148.5, 1),
        ("openaq-in-bengaluru-indiranagar", "Bengaluru Indiranagar", 12.9719, 77.6412, 28.3, 2),
        ("openaq-in-bengaluru-jayanagar", "Bengaluru Jayanagar", 12.9249, 77.5803, 32.1, 1),
        ("openaq-in-bengaluru-hebbal", "Bengaluru Hebbal", 13.0358, 77.5970, None, 12),  # Stale/missing
    ]

    records: List[AirQualityRecord] = []

    for sid, name, lat, lon, pm25_val, hrs_ago in stations:
        obs_time = fetched_at - timedelta(hours=hrs_ago)
        
        if pm25_val is None:
            # Skip stale station - report as warning
            continue

        rec = AirQualityRecord(
            source="OpenAQ_MOCK",
            station_id=sid,
            station_name=name,
            latitude=lat,
            longitude=lon,
            parameter="pm25",
            value=pm25_val,
            unit="ug/m3",
            observation_time=obs_time,
            fetched_at=fetched_at,
            provider_ids={"location_id": int(sid.split("-")[-1]) if sid.split("-")[-1].isdigit() else 1000 + hash(sid) % 1000, "sensor_id": 2000 + hash(sid) % 1000},
            raw={"mock": True, "original_param": "pm25"},
        )
        records.append(rec)

    obs_times = [r.observation_time for r in records]
    meta = SourceMeta(
        source="OpenAQ_MOCK",
        fetched_at=fetched_at,
        status="mock",
        newest_observation_time=max(obs_times) if obs_times else None,
        age_minutes=round((fetched_at - max(obs_times)).total_seconds() / 60, 1) if obs_times else 0,
        record_count=len(records),
        dropped_count=1,  # The stale station
        warnings=[
            "SYNTHETIC DEMO DATA - Not real air quality measurements.",
            "1 station (Hebbal) skipped: no recent data (last update >12h ago).",
            "Silk Board PM2.5 (148.5 ug/m3) is significantly elevated - simulated spike.",
        ],
        message="Generated synthetic AQ data: 1 spiked station (Silk Board), 2 normal, 1 stale.",
    )
    return FetchResult[AirQualityRecord](records=records, meta=meta)


def get_mock_weather(
    points: Optional[List[Tuple[float, float]]] = None,
) -> FetchResult[WeatherRecord]:
    """Generate synthetic weather with wind FROM fire cluster TO spiked AQ station."""
    fetched_at = _now_utc()

    if points is None:
        points = [(12.9716, 77.5946)]  # Default Bengaluru

    # Wind blowing FROM fire cluster (13.3, 77.5) TOWARD Silk Board (12.92, 77.62)
    # Fire cluster is NW of Silk Board, so wind FROM NW (315°) TOWARD SE (135°)
    # We'll set wind_direction_10m = 315 (FROM NW), wind_toward = 135 (TOWARD SE)
    wind_from = 315.0
    wind_toward = (wind_from + 180) % 360

    records: List[WeatherRecord] = []

    for lat, lon in points:
        obs_time = fetched_at - timedelta(minutes=5)

        # Hourly wind data for next 6 hours
        hourly = []
        for h in range(6):
            h_time = obs_time + timedelta(hours=h)
            hourly.append({
                "observation_time": _iso_utc(h_time),
                "wind_speed_10m": 12.0 + h * 0.5,
                "wind_direction_10m": 315.0 + h * 2,
                "wind_toward_deg": (315.0 + h * 2 + 180) % 360,
                "temperature_2m": 28.0 - h * 0.3,
            })

        rec = WeatherRecord(
            source="Open-Meteo_MOCK",
            latitude=lat,
            longitude=lon,
            wind_speed_10m=12.5,
            wind_direction_10m=wind_from,
            wind_toward_deg=wind_toward,
            temperature_2m=28.4,
            precipitation=0.0,
            observation_time=obs_time,
            fetched_at=fetched_at,
            hourly=hourly,
            raw={"mock": True},
        )
        records.append(rec)

    obs_times = [r.observation_time for r in records]
    meta = SourceMeta(
        source="Open-Meteo_MOCK",
        fetched_at=fetched_at,
        status="mock",
        newest_observation_time=max(obs_times) if obs_times else None,
        age_minutes=round((fetched_at - max(obs_times)).total_seconds() / 60, 1) if obs_times else 0,
        record_count=len(records),
        dropped_count=0,
        warnings=[
            "SYNTHETIC DEMO DATA - Not real weather observations.",
            "Wind direction 315° (FROM NW) aligns with fire cluster NW of Silk Board.",
        ],
        message=f"Generated {len(records)} synthetic weather records with wind aligned toward Silk Board.",
    )
    return FetchResult[WeatherRecord](records=records, meta=meta)


def get_mock_station_history(
    station_id: str = "openaq-in-bengaluru-silkboard",
    days: int = 7,
) -> List[Dict[str, Any]]:
    """
    Generate 7 days of hourly PM2.5 history for Isolation Forest training.
    Normal pattern: ~25-40 ug/m3 with diurnal variation.
    Spike on the most recent day around noon.
    """
    fetched_at = _now_utc()
    history = []
    base_lat, base_lon = 12.9172, 77.6228

    for d in range(days, 0, -1):
        day_start = fetched_at.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=d)
        
        for hour in range(24):
            obs_time = day_start + timedelta(hours=hour)
            
            # Base diurnal pattern: higher at night/morning rush, lower afternoon
            if 6 <= hour <= 9:
                base = 45 + (hour - 6) * 5  # Morning peak
            elif 10 <= hour <= 16:
                base = 30 - (hour - 10) * 1.5  # Afternoon drop
            elif 17 <= hour <= 21:
                base = 25 + (hour - 17) * 4  # Evening peak
            else:
                base = 22  # Night baseline
            
            # Add some noise
            import random
            val = base + random.uniform(-5, 5)
            
            # Inject anomaly spike on the last day around hour 11-13
            if d == 1 and 11 <= hour <= 13:
                val = 145 + random.uniform(-5, 5)
            
            val = max(5.0, min(500.0, val))  # Clamp
            
            history.append({
                "station_id": station_id,
                "latitude": base_lat,
                "longitude": base_lon,
                "parameter": "pm25",
                "value": round(val, 1),
                "unit": "ug/m3",
                "observation_time": _iso_utc(obs_time),
                "fetched_at": _iso_utc(fetched_at),
                "provider_ids": {"location_id": 3841, "sensor_id": 10243},
                "is_anomaly": d == 1 and 11 <= hour <= 13,
            })

    return history

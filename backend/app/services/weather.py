from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
import pandas as pd

from app.config import settings
from app.schemas.observations import FetchResult, SourceMeta, WeatherRecord
from app.services.cache import get_cached_data, set_cached_data
from app.services.common import build_source_meta, is_valid_coordinate, parse_utc_datetime, safe_http_get
from app.services.mock_data import get_mock_weather


def grid_round_point(lat: float, lon: float, precision: int = 1) -> Tuple[float, float]:
    """Round coordinates to 0.1 degree grid for spatial caching."""
    return round(float(lat), precision), round(float(lon), precision)


def calculate_wind_toward(wind_deg: float) -> float:
    """
    Calculate direction TOWARD which wind blows given meteorological
    wind direction FROM which wind blows.
    Formula: (dir + 180) % 360
    """
    return round((wind_deg + 180.0) % 360.0, 1)


def get_weather(
    points: List[Tuple[float, float]],
) -> FetchResult[WeatherRecord]:
    """
    Fetch current Open-Meteo weather and wind for a list of (lat, lon) coordinates.
    
    Args:
        points: List of (latitude, longitude) tuples.
        
    Returns:
        FetchResult[WeatherRecord] envelope. Never raises to caller.
    """
    fetched_at = datetime.now(timezone.utc)

    # Clean input points and remove duplicates based on 0.1 degree grid
    valid_points: List[Tuple[float, float]] = []
    grid_points: List[Tuple[float, float]] = []
    seen_grid = set()

    for p in points:
        if isinstance(p, (list, tuple)) and len(p) >= 2:
            lat, lon = p[0], p[1]
            if is_valid_coordinate(lat, lon):
                g_pt = grid_round_point(lat, lon)
                if g_pt not in seen_grid:
                    seen_grid.add(g_pt)
                    valid_points.append((float(lat), float(lon)))
                    grid_points.append(g_pt)

    if not valid_points:
        # Default to Bengaluru if no valid points provided
        valid_points = [(12.9716, 77.5946)]

    # 1. Check Mock Mode
    if settings.USE_MOCK_DATA:
        return get_mock_weather(points=valid_points)

    cache_key = f"weather_{sorted(grid_points)}"
    cached_dict = get_cached_data(cache_key, settings.CACHE_TTL_WEATHER_SEC)

    # Split latitude and longitude for batch request
    lats_str = ",".join(str(p[0]) for p in valid_points)
    lons_str = ",".join(str(p[1]) for p in valid_points)

    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lats_str,
        "longitude": lons_str,
        "current": "temperature_2m,wind_speed_10m,wind_direction_10m,precipitation",
        "hourly": "temperature_2m,wind_speed_10m,wind_direction_10m,precipitation",
        "forecast_days": 1,
        "timezone": "UTC",
    }

    resp, error_msg = safe_http_get(url, params=params)

    if error_msg or not resp or resp.status_code != 200:
        # Fallback to cache if available
        if cached_dict:
            try:
                cached_res = FetchResult[WeatherRecord].model_validate(cached_dict)
                cached_res.meta.status = "cached"
                cached_res.meta.warnings.append(f"Failed to fetch Open-Meteo weather: {error_msg}. Serving cached data.")
                return cached_res
            except Exception:
                pass

        meta = build_source_meta(
            source="Open-Meteo",
            fetched_at=fetched_at,
            status="unavailable",
            observation_times=[],
            error=f"Failed to fetch Open-Meteo weather: {error_msg}",
        )
        return FetchResult[WeatherRecord](records=[], meta=meta)

    try:
        raw_json = resp.json()
    except Exception as ex:
        meta = build_source_meta(
            source="Open-Meteo",
            fetched_at=fetched_at,
            status="unavailable",
            observation_times=[],
            error=f"Error parsing Open-Meteo JSON response: {str(ex)}",
        )
        return FetchResult[WeatherRecord](records=[], meta=meta)

    # Open-Meteo returns a single dict for 1 point, or a list of dicts for multiple points
    if isinstance(raw_json, dict):
        responses_list = [raw_json]
    elif isinstance(raw_json, list):
        responses_list = raw_json
    else:
        responses_list = []

    records: List[WeatherRecord] = []
    dropped_count = 0
    warnings: List[str] = ["Data is model-based weather from Open-Meteo API, not a local ground station observation."]

    for idx, data_item in enumerate(responses_list):
        orig_pt = valid_points[idx] if idx < len(valid_points) else (data_item.get("latitude"), data_item.get("longitude"))
        current = data_item.get("current") or {}

        time_str = current.get("time") or data_item.get("current_units", {}).get("time")
        obs_time = parse_utc_datetime(time_str) or fetched_at

        wind_spd = current.get("wind_speed_10m")
        wind_dir = current.get("wind_direction_10m")
        temp = current.get("temperature_2m")
        precip = current.get("precipitation")

        if wind_spd is None or wind_dir is None:
            dropped_count += 1
            continue

        try:
            w_spd = float(wind_spd)
            w_dir = float(wind_dir) % 360.0
            w_toward = calculate_wind_toward(w_dir)
            t_2m = float(temp) if temp is not None else None
            prcp = float(precip) if precip is not None else None
        except (ValueError, TypeError):
            dropped_count += 1
            continue

        # Extract hourly forecast list if present
        hourly_raw = data_item.get("hourly") or {}
        hourly_times = hourly_raw.get("time") or []
        hourly_list = []
        if isinstance(hourly_times, list) and hourly_times:
            h_speeds = hourly_raw.get("wind_speed_10m") or []
            h_dirs = hourly_raw.get("wind_direction_10m") or []
            h_temps = hourly_raw.get("temperature_2m") or []
            for h_i, h_t in enumerate(hourly_times[:12]):  # limit to next 12 hours
                h_dt = parse_utc_datetime(h_t)
                if h_dt:
                    h_spd_val = h_speeds[h_i] if h_i < len(h_speeds) else None
                    h_dir_val = h_dirs[h_i] if h_i < len(h_dirs) else None
                    h_tmp_val = h_temps[h_i] if h_i < len(h_temps) else None
                    hourly_list.append({
                        "observation_time": h_dt.isoformat(),
                        "wind_speed_10m": h_spd_val,
                        "wind_direction_10m": h_dir_val,
                        "wind_toward_deg": calculate_wind_toward(float(h_dir_val)) if h_dir_val is not None else None,
                        "temperature_2m": h_tmp_val,
                    })

        rec = WeatherRecord(
            source="Open-Meteo",
            latitude=float(orig_pt[0]),
            longitude=float(orig_pt[1]),
            wind_speed_10m=w_spd,
            wind_direction_10m=w_dir,
            wind_toward_deg=w_toward,
            temperature_2m=t_2m,
            precipitation=prcp,
            observation_time=obs_time,
            fetched_at=fetched_at,
            hourly=hourly_list if hourly_list else None,
            raw=data_item,
        )
        records.append(rec)

    obs_times = [r.observation_time for r in records]
    meta = build_source_meta(
        source="Open-Meteo",
        fetched_at=fetched_at,
        status="live",
        observation_times=obs_times,
        dropped_count=dropped_count,
        warnings=warnings,
        delay_threshold_hours=settings.WEATHER_DELAY_THRESHOLD_HOURS,
    )

    result = FetchResult[WeatherRecord](records=records, meta=meta)
    set_cached_data(cache_key, result.model_dump(mode="json"))
    return result


def get_historical_weather(
    lat: float,
    lon: float,
    start_date: str,
    end_date: str,
) -> FetchResult[WeatherRecord]:
    """
    Fetch historical weather time-series from Open-Meteo Historical API for ML training/evaluation.
    
    Args:
        lat, lon: Target coordinates.
        start_date, end_date: ISO date strings ('YYYY-MM-DD').
        
    Returns:
        FetchResult[WeatherRecord] containing hourly historical records.
    """
    fetched_at = datetime.now(timezone.utc)
    if not is_valid_coordinate(lat, lon):
        meta = build_source_meta(
            source="Open-Meteo_Historical",
            fetched_at=fetched_at,
            status="unavailable",
            observation_times=[],
            error="Invalid coordinates provided",
        )
        return FetchResult[WeatherRecord](records=[], meta=meta)

    url = "https://archive-api.open-meteo.com/v1/archive"
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": start_date,
        "end_date": end_date,
        "hourly": "temperature_2m,wind_speed_10m,wind_direction_10m,precipitation",
        "timezone": "UTC",
    }

    resp, error_msg = safe_http_get(url, params=params)
    if error_msg or not resp or resp.status_code != 200:
        meta = build_source_meta(
            source="Open-Meteo_Historical",
            fetched_at=fetched_at,
            status="unavailable",
            observation_times=[],
            error=f"Failed to fetch historical weather: {error_msg}",
        )
        return FetchResult[WeatherRecord](records=[], meta=meta)

    try:
        data = resp.json()
        hourly = data.get("hourly", {})
        times = hourly.get("time", [])
        temps = hourly.get("temperature_2m", [])
        speeds = hourly.get("wind_speed_10m", [])
        dirs = hourly.get("wind_direction_10m", [])
        precips = hourly.get("precipitation", [])

        records = []
        for i, t in enumerate(times):
            dt = parse_utc_datetime(t)
            if not dt:
                continue

            spd = float(speeds[i]) if i < len(speeds) and speeds[i] is not None else 0.0
            wdir = float(dirs[i]) if i < len(dirs) and dirs[i] is not None else 0.0
            wtow = calculate_wind_toward(wdir)
            tmp = float(temps[i]) if i < len(temps) and temps[i] is not None else None
            prc = float(precips[i]) if i < len(precips) and precips[i] is not None else None

            rec = WeatherRecord(
                source="Open-Meteo_Historical",
                latitude=float(lat),
                longitude=float(lon),
                wind_speed_10m=spd,
                wind_direction_10m=wdir,
                wind_toward_deg=wtow,
                temperature_2m=tmp,
                precipitation=prc,
                observation_time=dt,
                fetched_at=fetched_at,
                raw={"archive": True, "index": i},
            )
            records.append(rec)

        obs_times = [r.observation_time for r in records]
        meta = build_source_meta(
            source="Open-Meteo_Historical",
            fetched_at=fetched_at,
            status="historical",
            observation_times=obs_times,
            warnings=["Historical model data retrieved from Open-Meteo Archive API."],
        )
        return FetchResult[WeatherRecord](records=records, meta=meta)

    except Exception as ex:
        meta = build_source_meta(
            source="Open-Meteo_Historical",
            fetched_at=fetched_at,
            status="unavailable",
            observation_times=[],
            error=f"Error parsing historical weather JSON: {str(ex)}",
        )
        return FetchResult[WeatherRecord](records=[], meta=meta)

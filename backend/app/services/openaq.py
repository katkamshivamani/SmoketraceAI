from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple, Union

import pandas as pd

from app.config import settings
from app.schemas.observations import AirQualityRecord, FetchResult, SourceMeta
from app.services.cache import get_cached_data, set_cached_data
from app.services.common import build_source_meta, is_valid_coordinate, parse_utc_datetime, safe_http_get
from app.services.mock_data import get_mock_air_quality


def list_stations(
    bbox: Tuple[float, float, float, float] = (68.0, 6.0, 98.0, 36.0),
    max_stations: int = 100,
) -> List[Dict[str, Any]]:
    """
    Query OpenAQ v3 locations within bounding box to list available monitoring stations.
    
    Returns:
        List of station dictionary objects with id, name, latitude, longitude, parameters.
    """
    if settings.USE_MOCK_DATA or not settings.OPENAQ_API_KEY:
        # Return mock station metadata
        mock_aq = get_mock_air_quality(bbox)
        stations = {}
        for r in mock_aq.records:
            if r.station_id not in stations:
                stations[r.station_id] = {
                    "id": r.station_id,
                    "name": r.station_name,
                    "latitude": r.latitude,
                    "longitude": r.longitude,
                    "parameters": [r.parameter],
                    "provider": "OpenAQ_Mock",
                }
            elif r.parameter not in stations[r.station_id]["parameters"]:
                stations[r.station_id]["parameters"].append(r.parameter)
        return list(stations.values())

    west, south, east, north = bbox
    url = "https://api.openaq.org/v3/locations"
    headers = {"X-API-Key": settings.OPENAQ_API_KEY}
    params = {
        "bbox": f"{west},{south},{east},{north}",
        "limit": min(max_stations, 100),
    }

    resp, error = safe_http_get(url, params=params, headers=headers)
    if error or not resp or resp.status_code != 200:
        return []

    try:
        data = resp.json()
        results = data.get("results", [])
        stations_list = []
        for loc in results:
            loc_id = loc.get("id")
            name = loc.get("name") or f"Station-{loc_id}"
            coords = loc.get("coordinates") or {}
            lat = coords.get("latitude")
            lon = coords.get("longitude")

            if not is_valid_coordinate(lat, lon):
                continue

            sensors = loc.get("sensors", [])
            params_list = []
            for s in sensors:
                p_info = s.get("parameter") or {}
                p_name = (p_info.get("name") or "").lower()
                if p_name in ("pm25", "pm10", "pm2.5"):
                    params_list.append("pm25" if "2" in p_name else "pm10")

            stations_list.append({
                "id": str(loc_id),
                "name": name,
                "latitude": float(lat),
                "longitude": float(lon),
                "parameters": list(set(params_list)),
                "provider": loc.get("provider", {}).get("name") or "OpenAQ",
            })
        return stations_list
    except Exception:
        return []


def get_air_quality(
    bbox: Tuple[float, float, float, float] = (68.0, 6.0, 98.0, 36.0),
    parameters: Tuple[str, ...] = ("pm25", "pm10"),
    max_stations: int = 50,
    max_age_hours: float = 6.0,
) -> FetchResult[AirQualityRecord]:
    """
    Fetch ground air quality measurements from OpenAQ v3 API.
    
    Args:
        bbox: Bounding box tuple (west, south, east, north)
        parameters: Tuple of parameters to fetch ("pm25", "pm10")
        max_stations: Limit of stations to fetch
        max_age_hours: Skip stations older than max_age_hours (default 6h)
        
    Returns:
        FetchResult[AirQualityRecord] envelope. Never raises to caller.
    """
    fetched_at = datetime.now(timezone.utc)

    # 1. Check Mock Mode
    if settings.USE_MOCK_DATA:
        return get_mock_air_quality(bbox=bbox)

    # 2. Check API Key
    api_key = settings.OPENAQ_API_KEY
    if not api_key:
        cache_key = f"openaq_{bbox}_{parameters}"
        cached_dict = get_cached_data(cache_key, settings.CACHE_TTL_AQ_SEC)
        if cached_dict:
            res = FetchResult[AirQualityRecord].model_validate(cached_dict)
            res.meta.status = "cached"
            res.meta.warnings.append("OPENAQ_API_KEY not set. Serving cached air quality data.")
            return res

        meta = build_source_meta(
            source="OpenAQ",
            fetched_at=fetched_at,
            status="unavailable",
            observation_times=[],
            error="OPENAQ_API_KEY is missing. Set OPENAQ_API_KEY in environment or enable USE_MOCK_DATA=true.",
        )
        return FetchResult[AirQualityRecord](records=[], meta=meta)

    west, south, east, north = bbox
    bbox_str = f"{west:.4f},{south:.4f},{east:.4f},{north:.4f}"
    cache_key = f"openaq_{bbox_str}_{'_'.join(parameters)}"

    headers = {"X-API-Key": api_key}

    # Fetch locations
    loc_url = "https://api.openaq.org/v3/locations"
    loc_params = {
        "bbox": bbox_str,
        "limit": min(max_stations, 100),
    }

    resp, error_msg = safe_http_get(loc_url, params=loc_params, headers=headers)
    if error_msg or not resp or resp.status_code != 200:
        # Check cache fallback
        cached_dict = get_cached_data(cache_key, settings.CACHE_TTL_AQ_SEC)
        if cached_dict:
            try:
                cached_res = FetchResult[AirQualityRecord].model_validate(cached_dict)
                cached_res.meta.status = "cached"
                cached_res.meta.warnings.append(f"Failed to fetch OpenAQ locations: {error_msg}. Serving cached data.")
                return cached_res
            except Exception:
                pass

        meta = build_source_meta(
            source="OpenAQ",
            fetched_at=fetched_at,
            status="unavailable",
            observation_times=[],
            error=f"Failed to fetch locations from OpenAQ: {error_msg}",
        )
        return FetchResult[AirQualityRecord](records=[], meta=meta)

    try:
        loc_data = resp.json()
        locations = loc_data.get("results", [])
    except Exception as ex:
        meta = build_source_meta(
            source="OpenAQ",
            fetched_at=fetched_at,
            status="unavailable",
            observation_times=[],
            error=f"Error parsing OpenAQ locations JSON: {str(ex)}",
        )
        return FetchResult[AirQualityRecord](records=[], meta=meta)

    if not locations:
        meta = build_source_meta(
            source="OpenAQ",
            fetched_at=fetched_at,
            status="live",
            observation_times=[],
            message="No monitoring stations found in the requested bounding box.",
        )
        return FetchResult[AirQualityRecord](records=[], meta=meta)

    all_records: List[AirQualityRecord] = []
    dropped_count = 0
    skipped_stale_count = 0
    warnings: List[str] = []
    seen_keys = set()  # Deduplication (station_id, parameter, observation_time)

    for loc in locations:
        loc_id = loc.get("id")
        station_name = loc.get("name") or f"Station-{loc_id}"
        coords = loc.get("coordinates") or {}
        lat = coords.get("latitude")
        lon = coords.get("longitude")

        if not is_valid_coordinate(lat, lon):
            dropped_count += 1
            continue

        # Fetch latest measurements for location
        latest_url = f"https://api.openaq.org/v3/locations/{loc_id}/latest"
        latest_resp, latest_err = safe_http_get(latest_url, headers=headers)

        if latest_err or not latest_resp or latest_resp.status_code != 200:
            continue

        try:
            m_data = latest_resp.json()
            measurements = m_data.get("results", [])
        except Exception:
            continue

        for m in measurements:
            param_info = m.get("parameter") or {}
            p_raw = (param_info.get("name") or m.get("parameter") or "").lower()

            if "25" in p_raw or "2.5" in p_raw:
                param = "pm25"
            elif "10" in p_raw:
                param = "pm10"
            else:
                continue

            if param not in parameters:
                continue

            val = m.get("value")
            if val is None or pd.isna(val):
                dropped_count += 1
                continue

            try:
                f_val = float(val)
            except (ValueError, TypeError):
                dropped_count += 1
                continue

            # Missing value is NEVER 0; flag negative or absurdly high values (>2000)
            if f_val <= 0.0 or f_val > 2000.0:
                dropped_count += 1
                warnings.append(f"Dropped suspicious AQ value {f_val} at station {loc_id} ({param}).")
                continue

            # Unit normalization
            raw_unit = str(param_info.get("units") or m.get("unit") or "ug/m3")
            if raw_unit in ("µg/m³", "ug/m³", "µg/m3"):
                norm_unit = "ug/m3"
            else:
                norm_unit = raw_unit.strip()

            dt_dict = m.get("datetime") or {}
            obs_time_str = dt_dict.get("utc") or m.get("datetime")
            obs_time = parse_utc_datetime(obs_time_str)

            if not obs_time:
                dropped_count += 1
                continue

            # Check max age threshold
            age_hrs = (fetched_at - obs_time).total_seconds() / 3600.0
            if age_hrs > max_age_hours:
                skipped_stale_count += 1
                continue

            # Deduplication key
            dedupe_key = (str(loc_id), param, obs_time.isoformat())
            if dedupe_key in seen_keys:
                dropped_count += 1
                continue
            seen_keys.add(dedupe_key)

            rec = AirQualityRecord(
                source="OpenAQ",
                station_id=str(loc_id),
                station_name=station_name,
                latitude=float(lat),
                longitude=float(lon),
                parameter=param,
                value=f_val,
                unit=norm_unit,
                observation_time=obs_time,
                fetched_at=fetched_at,
                provider_ids={"location_id": loc_id, "sensor_id": m.get("sensorId")},
                raw=m,
            )
            all_records.append(rec)

    if skipped_stale_count > 0:
        warnings.append(f"Skipped {skipped_stale_count} station reading(s) older than {max_age_hours} hours.")

    obs_times = [r.observation_time for r in all_records]
    meta = build_source_meta(
        source="OpenAQ",
        fetched_at=fetched_at,
        status="live" if all_records else "live",
        observation_times=obs_times,
        dropped_count=dropped_count,
        warnings=warnings,
        delay_threshold_hours=settings.AQ_DELAY_THRESHOLD_HOURS,
    )

    result = FetchResult[AirQualityRecord](records=all_records, meta=meta)
    set_cached_data(cache_key, result.model_dump(mode="json"))
    return result

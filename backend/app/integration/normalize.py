"""Tolerant field-name normalizer for Person 1/2 outputs."""
from __future__ import annotations

import logging
import math
from datetime import datetime, timezone
from typing import Any, Optional

import pandas as pd

from app.schemas import FireDetection, AirQualityRecord, WeatherRecord, FireCluster, AnomalyRecord
from app.core.geo import haversine_km

logger = logging.getLogger(__name__)


# --- Field mapping dictionaries ---

FIRE_FIELD_MAP = {
    "latitude": ["latitude", "lat", "y"],
    "longitude": ["longitude", "lon", "lng", "x"],
    "observation_time": ["observation_time", "time", "acq_datetime", "timestamp", "datetime", "date"],
    "frp": ["frp", "fire_radiative_power", "frp_mw"],
    "confidence": ["confidence", "conf", "confidence_level"],
    "source": ["source"],
}

AQ_FIELD_MAP = {
    "station_id": ["station_id", "station", "id", "site_id", "location_id", "locationId", "sensors_id", "sensorsId"],
    "latitude": ["latitude", "lat", "y", "coordinates.latitude"],
    "longitude": ["longitude", "lon", "lng", "x", "coordinates.longitude"],
    "parameter": ["parameter", "param", "pollutant", "measurement"],
    "value": ["value", "val", "concentration", "measurement"],
    "unit": ["unit", "units"],
    "observation_time": ["observation_time", "time", "timestamp", "datetime", "date", "last_updated"],
    "station_name": ["station_name", "name", "location", "site_name"],
}

WEATHER_FIELD_MAP = {
    "latitude": ["latitude", "lat", "y"],
    "longitude": ["longitude", "lon", "lng", "x"],
    "wind_speed_10m": ["wind_speed_10m", "wind_speed", "windspeed", "ws", "speed"],
    "wind_direction_10m": ["wind_direction_10m", "wind_direction", "winddir", "wdir", "direction"],
    "wind_speed_unit": ["wind_speed_unit", "unit", "units"],
    "observation_time": ["observation_time", "time", "timestamp", "datetime", "date"],
}

CLUSTER_FIELD_MAP = {
    "cluster_id": ["cluster_id", "cluster", "label", "id", "cluster_label"],
    "centroid_lat": ["centroid_lat", "centroid_latitude", "lat", "latitude", "center_lat"],
    "centroid_lon": ["centroid_lon", "centroid_longitude", "lon", "longitude", "lng", "center_lon"],
    "detection_count": ["detection_count", "count", "size", "n_points", "num_points", "points"],
    "total_frp": ["total_frp", "frp_total", "frp_sum", "sum_frp", "total_frp_mw"],
    "average_frp": ["average_frp", "avg_frp", "mean_frp"],
    "max_frp": ["max_frp", "maximum_frp", "max_frp_mw", "peak_frp"],
    "first_observation_time": ["first_observation_time", "first_time", "start_time", "min_time"],
    "last_observation_time": ["last_observation_time", "last_time", "end_time", "max_time"],
    "radius_km": ["radius_km", "radius", "cluster_radius"],
    "points": ["points", "detections", "members", "fire_points"],
}

ANOMALY_FIELD_MAP = {
    "station_id": ["station_id", "station", "id", "site_id"],
    "parameter": ["parameter", "param", "pollutant"],
    "value": ["value", "val", "concentration", "measured_value"],
    "observation_time": ["observation_time", "time", "timestamp", "datetime", "date"],
    "is_anomaly": ["is_anomaly", "anomaly", "anomaly_label", "flag", "outlier", "is_outlier", "status"],
    "anomaly_score": ["anomaly_score", "score", "anomaly_score_normalized"],
    "method": ["method", "algorithm", "execution_mode"],
}


def _get_value(obj: dict, field_map: dict[str, list[str]], key: str) -> Any:
    """Get value from dict using field map."""
    for alt_key in field_map.get(key, [key]):
        if alt_key in obj:
            return obj[alt_key]
        # Handle nested keys like "coordinates.latitude"
        if "." in alt_key:
            parts = alt_key.split(".")
            val = obj
            try:
                for part in parts:
                    val = val[part]
                return val
            except (KeyError, TypeError):
                continue
    return None


def _to_float(value: Any) -> Optional[float]:
    """Coerce a value to a finite float, else None.

    Handles numeric strings, nested {"value": ...} dicts, numpy scalars,
    and rejects NaN/Infinity so invalid JSON can never reach the client.
    """
    if value is None:
        return None
    if isinstance(value, dict):
        for key in ("value", "val", "concentration", "measurement", "pm25", "pm10"):
            if key in value:
                return _to_float(value[key])
        return None
    if hasattr(value, "item") and not isinstance(value, (list, tuple)):
        try:
            value = value.item()
        except (ValueError, TypeError):
            return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(result) or math.isinf(result):
        return None
    return result


def _json_safe(value: Any) -> Any:
    """Convert arbitrary upstream values to JSON-safe primitives.

    Handles numpy scalars, pandas Timestamps/NaT, datetimes, NaN/Infinity,
    nested dicts/lists. Guarantees `json.dumps(..., allow_nan=False)` works.
    """
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    if isinstance(value, datetime):
        try:
            if pd.isna(value):
                return None
        except (TypeError, ValueError):
            pass
        try:
            return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        except (ValueError, OSError):
            return None
    if hasattr(value, "item") and not isinstance(value, (list, tuple, dict)):
        try:
            return _json_safe(value.item())
        except (ValueError, TypeError):
            pass
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    return str(value)


def _as_dict(item: Any) -> Optional[dict]:
    """Coerce a Pydantic model or plain dict to a dict."""
    if isinstance(item, dict):
        return item
    if hasattr(item, "model_dump"):
        try:
            dumped = item.model_dump()
        except Exception:
            return None
        return dumped if isinstance(dumped, dict) else None
    return None


def _to_list(obj: Any) -> list[dict]:
    """Convert various input types to list of dicts.

    Handles Person 1's Pydantic ``FetchResult`` envelope (``records``),
    wrapped dicts, DataFrames, and lists of Pydantic models.
    """
    if obj is None:
        return []
    if isinstance(obj, list):
        records = []
        for item in obj:
            record = _as_dict(item)
            if record is not None:
                records.append(record)
        return records
    if isinstance(obj, dict):
        # Check for common wrapper keys. "clusters" must be checked before
        # "detections" because Person 2 returns both in one dict.
        for wrapper_key in ["data", "results", "items", "records", "clusters", "anomalies", "detections"]:
            if wrapper_key in obj:
                return _to_list(obj[wrapper_key])
        # Single record
        return [obj]
    if isinstance(obj, pd.DataFrame):
        return obj.to_dict("records")
    # Pydantic model / object exposing model_dump()
    record = _as_dict(obj)
    if record is not None:
        return _to_list(record)
    return []


def _parse_time(time_val: Any) -> Optional[str]:
    """Parse time value to ISO-8601 UTC string ending in Z.

    Naive datetimes/strings are treated as UTC (the upstream convention),
    never as the server's local timezone.
    """
    if time_val is None:
        return None
    if isinstance(time_val, dict):
        # OpenAQ v3: {"utc": "...", "local": "..."} and similar wrappers
        for key in ("utc", "time", "datetime", "value", "local"):
            if key in time_val:
                return _parse_time(time_val[key])
        return None
    if isinstance(time_val, str):
        text = time_val.strip()
        if not text:
            return None
        if text.endswith("Z"):
            return text
        if text.endswith("+00:00"):
            return text[:-6] + "Z"
        # Try to parse and reformat
        try:
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        except ValueError:
            return text  # Return as-is, let Pydantic validate
    if isinstance(time_val, (int, float)):
        # Assume Unix timestamp (seconds; tolerate milliseconds)
        try:
            ts = float(time_val)
            if ts > 1e11:  # milliseconds
                ts = ts / 1000.0
            dt = datetime.fromtimestamp(ts, tz=timezone.utc)
            return dt.isoformat().replace("+00:00", "Z")
        except (ValueError, OSError, OverflowError):
            return None
    if isinstance(time_val, datetime):
        try:
            if pd.isna(time_val):
                return None
            if time_val.tzinfo is None:
                time_val = time_val.replace(tzinfo=timezone.utc)
            return time_val.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        except (ValueError, OSError):
            return None
    return None


def _normalize_confidence(conf: Any) -> Optional[str]:
    """Normalize confidence value to high|nominal|low."""
    if conf is None:
        return None
    if isinstance(conf, str):
        text = conf.strip().lower()
        mapping = {
            "l": "low", "low": "low",
            "n": "nominal", "nominal": "nominal", "medium": "nominal",
            "h": "high", "high": "high",
        }
        return mapping.get(text, text or None)
    conf_num = _to_float(conf)
    if conf_num is None:
        return None
    # MODIS confidence: 0-100, VIIRS: 0-1 (or 0-100)
    if conf_num > 1:
        conf_num = conf_num / 100.0
    if conf_num >= 0.8:
        return "high"
    if conf_num >= 0.3:
        return "nominal"
    return "low"


def _normalize_wind_speed(speed: Any, unit: Optional[str] = None) -> Optional[float]:
    """Normalize wind speed to km/h."""
    speed_num = _to_float(speed)
    if speed_num is None:
        return None
    if unit and "m/s" in str(unit).lower():
        return speed_num * 3.6
    # Assume km/h if no unit or unknown (Open-Meteo default)
    return speed_num


def _normalize_wind_direction(direction: Any) -> Optional[float]:
    """Normalize wind direction to 0-360 degrees."""
    direction_num = _to_float(direction)
    if direction_num is None:
        return None
    return direction_num % 360.0


def _normalize_parameter(param: Any) -> str:
    """Normalize parameter name."""
    if param is None:
        return "unknown"
    if isinstance(param, dict):
        for key in ("name", "parameter", "code", "id", "displayName"):
            if param.get(key) is not None:
                param = param[key]
                break
    param = str(param).lower().strip()
    if "pm2.5" in param or "pm25" in param:
        return "pm25"
    if "pm10" in param:
        return "pm10"
    return param


def normalize_fires(raw: Any) -> tuple[list[FireDetection], list[str]]:
    """Normalize fire detections from various formats."""
    records = _to_list(raw)
    normalized = []
    warnings = []
    
    for i, rec in enumerate(records):
        try:
            lat = _get_value(rec, FIRE_FIELD_MAP, "latitude")
            lon = _get_value(rec, FIRE_FIELD_MAP, "longitude")
            time_str = _get_value(rec, FIRE_FIELD_MAP, "observation_time")
            
            if lat is None or lon is None:
                warnings.append(f"Fire record {i}: missing coordinates")
                continue
            
            lat = _to_float(lat)
            lon = _to_float(lon)
            if lat is None or lon is None:
                warnings.append(f"Fire record {i}: non-numeric coordinates")
                continue
            
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                warnings.append(f"Fire record {i}: invalid coordinates ({lat}, {lon})")
                continue
            
            time_norm = _parse_time(time_str)
            if time_norm is None:
                warnings.append(f"Fire record {i}: invalid time '{time_str}'")
                continue
            
            frp = _get_value(rec, FIRE_FIELD_MAP, "frp")
            conf = _get_value(rec, FIRE_FIELD_MAP, "confidence")
            
            normalized.append(FireDetection(
                source=_get_value(rec, FIRE_FIELD_MAP, "source") or "NASA_FIRMS",
                latitude=lat,
                longitude=lon,
                observation_time=time_norm,
                frp=_to_float(frp),
                confidence=_normalize_confidence(conf),
                station_name=_get_value(rec, FIRE_FIELD_MAP, "station_name"),
                fetched_at=_parse_time(_get_value(rec, FIRE_FIELD_MAP, "fetched_at")),
                provider_id=str(_get_value(rec, FIRE_FIELD_MAP, "provider_id") or ""),
                raw=_json_safe(rec),
            ))
        except Exception as e:
            warnings.append(f"Fire record {i}: normalization error: {e}")
    
    # Deduplicate by (lat, lon, time)
    seen = set()
    deduped = []
    for f in normalized:
        key = (round(f.latitude, 4), round(f.longitude, 4), f.observation_time)
        if key not in seen:
            seen.add(key)
            deduped.append(f)
    
    if len(deduped) != len(normalized):
        warnings.append(f"Deduplicated {len(normalized)} fire records to {len(deduped)}")
    
    return deduped, warnings


def normalize_air_quality(raw: Any) -> tuple[list[AirQualityRecord], list[str]]:
    """Normalize air quality records."""
    records = _to_list(raw)
    normalized = []
    warnings = []
    
    # Group by (station_id, parameter) to keep latest
    latest_by_station_param: dict[tuple[str, str], AirQualityRecord] = {}
    
    for i, rec in enumerate(records):
        try:
            station_id = _get_value(rec, AQ_FIELD_MAP, "station_id")
            lat = _get_value(rec, AQ_FIELD_MAP, "latitude")
            lon = _get_value(rec, AQ_FIELD_MAP, "longitude")
            param = _get_value(rec, AQ_FIELD_MAP, "parameter")
            value = _get_value(rec, AQ_FIELD_MAP, "value")
            time_str = _get_value(rec, AQ_FIELD_MAP, "observation_time")
            
            if station_id is None:
                warnings.append(f"AQ record {i}: missing station_id")
                continue
            if lat is None or lon is None:
                warnings.append(f"AQ record {i}: missing coordinates")
                continue
            if param is None:
                warnings.append(f"AQ record {i}: missing parameter")
                continue
            
            lat = _to_float(lat)
            lon = _to_float(lon)
            if lat is None or lon is None:
                warnings.append(f"AQ record {i}: non-numeric coordinates")
                continue
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                warnings.append(f"AQ record {i}: invalid coordinates ({lat}, {lon})")
                continue
            
            value_num = _to_float(value)
            if value_num is None:
                warnings.append(f"AQ record {i}: missing/invalid value")
                continue
            
            time_norm = _parse_time(time_str)
            if time_norm is None:
                warnings.append(f"AQ record {i}: invalid time '{time_str}'")
                continue
            
            param_norm = _normalize_parameter(param)
            unit = _get_value(rec, AQ_FIELD_MAP, "unit")
            if unit is None and isinstance(param, dict):
                unit = param.get("units") or param.get("unit")
            unit = unit or "ug/m3"
            
            record = AirQualityRecord(
                source=_get_value(rec, AQ_FIELD_MAP, "source") or "OpenAQ",
                station_id=str(station_id),
                latitude=lat,
                longitude=lon,
                parameter=param_norm,
                value=value_num,
                unit=str(unit),
                observation_time=time_norm,
                station_name=_get_value(rec, AQ_FIELD_MAP, "station_name"),
                fetched_at=_parse_time(_get_value(rec, AQ_FIELD_MAP, "fetched_at")),
                provider_id=str(_get_value(rec, AQ_FIELD_MAP, "provider_id") or ""),
                raw=_json_safe(rec),
            )
            
            key = (str(station_id), param_norm)
            existing = latest_by_station_param.get(key)
            if existing is None or record.observation_time > existing.observation_time:
                latest_by_station_param[key] = record
                
        except Exception as e:
            warnings.append(f"AQ record {i}: normalization error: {e}")
    
    normalized = list(latest_by_station_param.values())
    
    # Prefer PM2.5 ordering
    normalized.sort(key=lambda x: (x.parameter != "pm25", x.station_id))
    
    return normalized, warnings


def normalize_weather(raw: Any) -> tuple[list[WeatherRecord], list[str]]:
    """Normalize weather records."""
    records = _to_list(raw)
    normalized = []
    warnings = []
    
    for i, rec in enumerate(records):
        try:
            # Tolerate Open-Meteo style {"current": {...}} nesting
            if isinstance(rec.get("current"), dict):
                merged = dict(rec)
                merged.update(rec["current"])
                rec = merged
            
            lat = _get_value(rec, WEATHER_FIELD_MAP, "latitude")
            lon = _get_value(rec, WEATHER_FIELD_MAP, "longitude")
            time_str = _get_value(rec, WEATHER_FIELD_MAP, "observation_time")
            
            if lat is None or lon is None:
                warnings.append(f"Weather record {i}: missing coordinates")
                continue
            
            lat = _to_float(lat)
            lon = _to_float(lon)
            if lat is None or lon is None:
                warnings.append(f"Weather record {i}: non-numeric coordinates")
                continue
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                warnings.append(f"Weather record {i}: invalid coordinates ({lat}, {lon})")
                continue
            
            time_norm = _parse_time(time_str)
            if time_norm is None:
                warnings.append(f"Weather record {i}: invalid time '{time_str}'")
                continue
            
            wind_speed = _normalize_wind_speed(
                _get_value(rec, WEATHER_FIELD_MAP, "wind_speed_10m"),
                _get_value(rec, WEATHER_FIELD_MAP, "wind_speed_unit"),
            )
            wind_dir = _normalize_wind_direction(
                _get_value(rec, WEATHER_FIELD_MAP, "wind_direction_10m")
            )
            
            normalized.append(WeatherRecord(
                source=_get_value(rec, WEATHER_FIELD_MAP, "source") or "Open-Meteo",
                latitude=lat,
                longitude=lon,
                wind_speed_10m=wind_speed,
                wind_direction_10m=wind_dir,
                observation_time=time_norm,
                fetched_at=_parse_time(_get_value(rec, WEATHER_FIELD_MAP, "fetched_at")),
                provider_id=str(_get_value(rec, WEATHER_FIELD_MAP, "provider_id") or ""),
                raw=_json_safe(rec),
            ))
        except Exception as e:
            warnings.append(f"Weather record {i}: normalization error: {e}")
    
    return normalized, warnings


def _cluster_key(value: Any) -> str:
    """Normalize a cluster label so int/float/str labels join consistently."""
    try:
        number = float(value)
        if number.is_integer():
            return str(int(number))
    except (TypeError, ValueError):
        pass
    return str(value).strip().lower()


def normalize_clusters(
    raw: Any,
    fire_detections: Optional[list[FireDetection]] = None
) -> tuple[list[FireCluster], list[str]]:
    """Normalize fire clusters, computing missing fields from raw detections if needed."""
    records = _to_list(raw)
    normalized = []
    warnings = []
    
    # Person 2 returns {"clusters": [...], "detections": [...]}. Group the
    # member detections so cluster FRP, radius, times and map hulls survive
    # even when the cluster record itself only has centroid + average FRP.
    raw_detections: list[dict] = []
    if isinstance(raw, dict):
        raw_detections = _to_list(raw.get("detections"))
    elif hasattr(raw, "model_dump"):
        try:
            dumped = raw.model_dump()
            if isinstance(dumped, dict):
                raw_detections = _to_list(dumped.get("detections"))
        except Exception:
            pass
    
    detections_by_cluster: dict[str, list[dict]] = {}
    for det in raw_detections:
        det_cluster = _get_value(det, CLUSTER_FIELD_MAP, "cluster_id")
        if det_cluster is None:
            continue
        detections_by_cluster.setdefault(_cluster_key(det_cluster), []).append(det)
    
    for i, rec in enumerate(records):
        try:
            cluster_id = _get_value(rec, CLUSTER_FIELD_MAP, "cluster_id")
            if cluster_id is None:
                warnings.append(f"Cluster {i}: missing cluster_id")
                continue
            
            # Skip noise clusters
            if _cluster_key(cluster_id) in ("-1", "noise", "none", "null"):
                continue
            
            centroid_lat = _get_value(rec, CLUSTER_FIELD_MAP, "centroid_lat")
            centroid_lon = _get_value(rec, CLUSTER_FIELD_MAP, "centroid_lon")
            points = _get_value(rec, CLUSTER_FIELD_MAP, "points")
            point_list = _to_list(points) if points else []
            if not point_list:
                point_list = detections_by_cluster.get(_cluster_key(cluster_id), [])
            
            # Derive a centroid from member points when Person 2 omits it
            if centroid_lat is None or centroid_lon is None:
                derived = []
                for p in point_list:
                    plat = _to_float(_get_value(p, FIRE_FIELD_MAP, "latitude"))
                    plon = _to_float(_get_value(p, FIRE_FIELD_MAP, "longitude"))
                    if plat is not None and plon is not None:
                        derived.append((plat, plon))
                if derived:
                    centroid_lat = sum(a for a, _ in derived) / len(derived)
                    centroid_lon = sum(b for _, b in derived) / len(derived)
                else:
                    warnings.append(f"Cluster {cluster_id}: missing centroid coordinates")
                    continue
            
            centroid_lat = _to_float(centroid_lat)
            centroid_lon = _to_float(centroid_lon)
            if centroid_lat is None or centroid_lon is None:
                warnings.append(f"Cluster {cluster_id}: non-numeric centroid")
                continue
            
            if not (-90 <= centroid_lat <= 90 and -180 <= centroid_lon <= 180):
                warnings.append(f"Cluster {cluster_id}: invalid centroid ({centroid_lat}, {centroid_lon})")
                continue
            
            detection_count = _get_value(rec, CLUSTER_FIELD_MAP, "detection_count")
            total_frp = _get_value(rec, CLUSTER_FIELD_MAP, "total_frp")
            average_frp = _get_value(rec, CLUSTER_FIELD_MAP, "average_frp")
            max_frp = _get_value(rec, CLUSTER_FIELD_MAP, "max_frp")
            radius_km = _get_value(rec, CLUSTER_FIELD_MAP, "radius_km")
            
            first_time = _parse_time(_get_value(rec, CLUSTER_FIELD_MAP, "first_observation_time"))
            last_time = _parse_time(_get_value(rec, CLUSTER_FIELD_MAP, "last_observation_time"))
            
            # If missing total_frp, radius_km, or times, try to compute from points
            if (total_frp is None or radius_km is None or first_time is None or last_time is None) and point_list:
                try:
                    if point_list:
                        lats = []
                        lons = []
                        frps = []
                        times = []
                        for p in point_list:
                            plat = _to_float(_get_value(p, FIRE_FIELD_MAP, "latitude"))
                            plon = _to_float(_get_value(p, FIRE_FIELD_MAP, "longitude"))
                            pfrp = _to_float(_get_value(p, FIRE_FIELD_MAP, "frp"))
                            ptime = _parse_time(_get_value(p, FIRE_FIELD_MAP, "observation_time"))
                            
                            if plat is not None and plon is not None:
                                lats.append(plat)
                                lons.append(plon)
                            if pfrp is not None:
                                frps.append(pfrp)
                            if ptime:
                                times.append(ptime)
                        
                        if total_frp is None and frps:
                            total_frp = sum(frps)
                        if max_frp is None and frps:
                            max_frp = max(frps)
                        if radius_km is None and lats and lons:
                            # Max distance from centroid to any point
                            max_dist = 0.0
                            for plat, plon in zip(lats, lons):
                                d = haversine_km(centroid_lat, centroid_lon, plat, plon)
                                max_dist = max(max_dist, d)
                            radius_km = max_dist
                        if first_time is None and times:
                            first_time = min(times)
                        if last_time is None and times:
                            last_time = max(times)
                except Exception as e:
                    warnings.append(f"Cluster {cluster_id}: failed to compute missing fields from points: {e}")
            
            detection_count_int = 0
            count_num = _to_float(detection_count)
            if count_num is None and point_list:
                count_num = float(len(point_list))
            if count_num is not None:
                detection_count_int = int(count_num)
            
            total_frp_num = _to_float(total_frp)
            if total_frp_num is None:
                avg_num = _to_float(average_frp)
                if avg_num is not None and detection_count_int > 0:
                    total_frp_num = avg_num * detection_count_int
            
            normalized.append(FireCluster(
                cluster_id=str(cluster_id),
                centroid_lat=centroid_lat,
                centroid_lon=centroid_lon,
                detection_count=detection_count_int,
                total_frp=total_frp_num,
                max_frp=_to_float(max_frp),
                first_observation_time=first_time,
                last_observation_time=last_time,
                radius_km=_to_float(radius_km),
                points=_json_safe(point_list) if point_list else None,
            ))
        except Exception as e:
            warnings.append(f"Cluster {i}: normalization error: {e}")
    
    return normalized, warnings


def normalize_anomalies(raw: Any) -> tuple[list[AnomalyRecord], list[str]]:
    """Normalize anomaly records, converting sklearn scores if needed."""
    records = _to_list(raw)
    normalized = []
    warnings = []
    
    for i, rec in enumerate(records):
        try:
            station_id = _get_value(rec, ANOMALY_FIELD_MAP, "station_id")
            if station_id is None:
                warnings.append(f"Anomaly {i}: missing station_id")
                continue
            
            param = _get_value(rec, ANOMALY_FIELD_MAP, "parameter")
            if param is None:
                warnings.append(f"Anomaly {i}: missing parameter")
                continue
            
            value = _get_value(rec, ANOMALY_FIELD_MAP, "value")
            value_num = _to_float(value)
            if value_num is None:
                warnings.append(f"Anomaly {i}: missing/invalid value")
                continue
            
            time_str = _get_value(rec, ANOMALY_FIELD_MAP, "observation_time")
            time_norm = _parse_time(time_str)
            if time_norm is None:
                warnings.append(f"Anomaly {i}: invalid time '{time_str}'")
                continue
            
            # Handle is_anomaly - accept various formats
            is_anomaly_raw = _get_value(rec, ANOMALY_FIELD_MAP, "is_anomaly")
            is_anomaly: Optional[bool] = None
            if is_anomaly_raw is not None:
                if isinstance(is_anomaly_raw, bool):
                    is_anomaly = is_anomaly_raw
                elif isinstance(is_anomaly_raw, (int, float)):
                    # sklearn returns -1 for outliers, 1 for inliers
                    is_anomaly = is_anomaly_raw == -1
                elif isinstance(is_anomaly_raw, str):
                    is_anomaly = is_anomaly_raw.lower() in ("true", "1", "yes", "anomaly", "outlier", "flagged")
            
            # Handle anomaly_score - convert sklearn score_samples if negative
            anomaly_score_raw = _get_value(rec, ANOMALY_FIELD_MAP, "anomaly_score")
            anomaly_score: Optional[float] = None
            raw_score = _to_float(anomaly_score_raw)
            if raw_score is not None:
                score = raw_score
                # sklearn score_samples: negative, lower = more unusual
                # Convert using: clip((-raw - 0.3) / 0.4, 0, 1)
                if score < 0:
                    score = max(0.0, min(1.0, (-score - 0.3) / 0.4))
                    warnings.append("Converted sklearn anomaly score (negative) to 0-1 scale")
                else:
                    # Assume already 0-1, clip
                    score = max(0.0, min(1.0, score))
                anomaly_score = score
            
            method = _get_value(rec, ANOMALY_FIELD_MAP, "method") or "isolation_forest"
            
            normalized.append(AnomalyRecord(
                station_id=str(station_id),
                parameter=_normalize_parameter(param),
                value=value_num,
                observation_time=time_norm,
                is_anomaly=is_anomaly,
                anomaly_score=anomaly_score,
                method=str(method),
            ))
        except Exception as e:
            warnings.append(f"Anomaly {i}: normalization error: {e}")
    
    return normalized, warnings
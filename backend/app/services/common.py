import math
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple, TypeVar
import requests

from app.config import settings
from app.schemas.observations import SourceMeta, StatusType

T = TypeVar("T")


def safe_http_get(
    url: str,
    params: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: Optional[int] = None,
    max_retries: Optional[int] = None,
) -> Tuple[Optional[requests.Response], Optional[str]]:
    """
    Perform a robust HTTP GET request with retries, exponential backoff,
    and Retry-After support.
    
    Returns:
        (response_object, error_message)
        If successful, error_message is None.
        If failed, response_object is None (or last response) and error_message describes failure.
    """
    if timeout is None:
        timeout = settings.HTTP_TIMEOUT_SEC
    if max_retries is None:
        max_retries = settings.MAX_RETRIES

    session = requests.Session()
    headers = headers or {}
    
    # User-Agent identification
    if "User-Agent" not in headers:
        headers["User-Agent"] = "SmokeTrace-AI/1.0 (Hackathon Integration Service)"

    last_error: Optional[str] = None
    last_response: Optional[requests.Response] = None

    for attempt in range(max_retries + 1):
        try:
            resp = session.get(url, params=params, headers=headers, timeout=timeout)
            last_response = resp

            # If 200 OK, return immediately
            if resp.status_code == 200:
                return resp, None

            # Handle 429 Too Many Requests or Server Errors 5xx
            if resp.status_code in (429, 500, 502, 503, 504):
                last_error = f"HTTP {resp.status_code}: {resp.reason}"
                if attempt < max_retries:
                    # Check Retry-After header
                    retry_after = resp.headers.get("Retry-After")
                    if retry_after and retry_after.isdigit():
                        sleep_time = float(retry_after)
                    else:
                        sleep_time = settings.BACKOFF_FACTOR * (2 ** attempt)
                    time.sleep(sleep_time)
                    continue
                else:
                    return resp, f"HTTP {resp.status_code} after {max_retries + 1} attempts"

            # Other 4xx client errors (e.g. 401, 403, 404, 400) - don't retry, return error
            return resp, f"HTTP {resp.status_code}: {resp.text[:200]}"

        except requests.exceptions.Timeout:
            last_error = f"Connection timeout after {timeout}s"
            if attempt < max_retries:
                time.sleep(settings.BACKOFF_FACTOR * (2 ** attempt))
                continue
        except requests.exceptions.RequestException as e:
            last_error = f"Network request error: {str(e)}"
            if attempt < max_retries:
                time.sleep(settings.BACKOFF_FACTOR * (2 ** attempt))
                continue

    return last_response, last_error or "Max retries exceeded"


def parse_utc_datetime(val: Any) -> Optional[datetime]:
    """
    Parse a datetime input (str, int timestamp, or datetime) into a timezone-aware UTC datetime.
    Returns None if parsing fails.
    """
    if val is None:
        return None

    if isinstance(val, datetime):
        if val.tzinfo is None:
            return val.replace(tzinfo=timezone.utc)
        return val.astimezone(timezone.utc)

    if isinstance(val, (int, float)):
        # Epoch timestamp
        try:
            return datetime.fromtimestamp(val, tz=timezone.utc)
        except Exception:
            return None

    if isinstance(val, str):
        val = val.strip()
        if not val:
            return None
        try:
            # Handle standard ISO8601 strings
            dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except Exception:
            pass

        # Try pandas to_datetime parsing for non-standard formats
        try:
            import pandas as pd
            dt_pd = pd.to_datetime(val, utc=True)
            if pd.notna(dt_pd):
                return dt_pd.to_pydatetime()
        except Exception:
            pass

    return None


def is_valid_coordinate(lat: Any, lon: Any) -> bool:
    """Validate latitude [-90, 90] and longitude [-180, 180]."""
    try:
        f_lat = float(lat)
        f_lon = float(lon)
        if math.isnan(f_lat) or math.isnan(f_lon) or math.isinf(f_lat) or math.isinf(f_lon):
            return False
        return -90.0 <= f_lat <= 90.0 and -180.0 <= f_lon <= 180.0
    except (ValueError, TypeError):
        return False


def build_source_meta(
    source: str,
    fetched_at: datetime,
    status: StatusType,
    observation_times: List[datetime],
    dropped_count: int = 0,
    warnings: Optional[List[str]] = None,
    error: Optional[str] = None,
    message: Optional[str] = None,
    delay_threshold_hours: float = 3.0,
) -> SourceMeta:
    """
    Construct a SourceMeta instance, calculating newest_observation_time,
    age_minutes, and updating status to 'delayed' if data is old.
    """
    warnings_list = warnings.copy() if warnings else []
    record_count = len(observation_times)

    newest_time: Optional[datetime] = None
    age_minutes: Optional[float] = None

    if observation_times:
        # Sort and pick newest
        valid_times = [t for t in observation_times if t is not None]
        if valid_times:
            newest_time = max(valid_times)
            diff_sec = (fetched_at - newest_time).total_seconds()
            age_minutes = round(diff_sec / 60.0, 2)

            # Check delay threshold if currently marked live
            if status == "live" and age_minutes > (delay_threshold_hours * 60.0):
                status = "delayed"
                warnings_list.append(
                    f"Data is delayed by {age_minutes:.1f} minutes (threshold: {delay_threshold_hours * 60:.0f} mins)."
                )

    if message is None:
        if status == "live":
            message = f"Fetched {record_count} live record(s) from {source} successfully."
        elif status == "delayed":
            message = f"Fetched {record_count} record(s) from {source} (delayed by {age_minutes or 0:.1f} mins)."
        elif status == "cached":
            message = f"Served {record_count} cached record(s) from {source} fallback cache."
        elif status == "unavailable":
            message = f"Data from {source} is currently unavailable: {error or 'Unknown error'}."
        elif status == "mock":
            message = f"Loaded {record_count} synthetic demo record(s) for {source}."
        else:
            message = f"Retrieved {record_count} record(s) from {source}."

    return SourceMeta(
        source=source,
        fetched_at=fetched_at,
        status=status,
        newest_observation_time=newest_time,
        age_minutes=age_minutes,
        record_count=record_count,
        dropped_count=dropped_count,
        warnings=warnings_list,
        error=error,
        message=message,
    )

"""Source freshness evaluation for SmokeTrace."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from app.config import get_settings
from app.schemas import FreshnessStatus


class SourceType(str, Enum):
    """Data source types."""
    FIRE = "fire"
    AIR_QUALITY = "air_quality"
    WEATHER = "weather"


@dataclass(frozen=True)
class FreshnessThresholds:
    """Freshness thresholds in hours."""
    live_hours: float
    delayed_hours: float


# Default thresholds (can be overridden by config)
DEFAULT_THRESHOLDS = {
    SourceType.FIRE: FreshnessThresholds(live_hours=3.0, delayed_hours=24.0),
    SourceType.AIR_QUALITY: FreshnessThresholds(live_hours=2.0, delayed_hours=24.0),
    SourceType.WEATHER: FreshnessThresholds(live_hours=3.0, delayed_hours=6.0),
}


def parse_iso_time(time_str: Optional[str]) -> Optional[datetime]:
    """Parse ISO-8601 time string to UTC datetime."""
    if not time_str:
        return None
    try:
        # Handle both Z and +00:00 suffixes
        if time_str.endswith("Z"):
            time_str = time_str[:-1] + "+00:00"
        return datetime.fromisoformat(time_str).astimezone(timezone.utc)
    except (ValueError, AttributeError):
        return None


def evaluate_freshness(
    source_type: SourceType,
    latest_observation_time: Optional[str],
    fetched_at: Optional[str],
    is_cached: bool = False,
    is_demo: bool = False
) -> tuple[FreshnessStatus, Optional[float]]:
    """Evaluate freshness status and age in minutes.
    
    Returns:
        Tuple of (status, age_minutes)
    """
    if is_demo:
        return FreshnessStatus.DEMO, None
    
    if is_cached:
        return FreshnessStatus.CACHED, None
    
    now = datetime.now(timezone.utc)
    obs_time = parse_iso_time(latest_observation_time)
    fetch_time = parse_iso_time(fetched_at)
    
    # Use observation time if available, else fetch time
    reference_time = obs_time or fetch_time
    
    if reference_time is None:
        return FreshnessStatus.UNAVAILABLE, None
    
    age_minutes = (now - reference_time).total_seconds() / 60.0
    age_hours = age_minutes / 60.0
    
    thresholds = DEFAULT_THRESHOLDS.get(source_type, FreshnessThresholds(3.0, 24.0))
    
    if age_hours <= thresholds.live_hours:
        return FreshnessStatus.LIVE, age_minutes
    elif age_hours <= thresholds.delayed_hours:
        return FreshnessStatus.DELAYED, age_minutes
    else:
        return FreshnessStatus.HISTORICAL, age_minutes


def build_source_freshness(
    source_type: SourceType,
    provider: str,
    records: list[dict],
    latest_observation_time: Optional[str] = None,
    fetched_at: Optional[str] = None,
    is_cached: bool = False,
    is_demo: bool = False
) -> dict:
    """Build source freshness dict for meta.sources."""
    # Find latest observation time from records if not provided
    if latest_observation_time is None and records:
        times = []
        for r in records:
            t = r.get("observation_time") or r.get("time") or r.get("acq_datetime") or r.get("timestamp")
            if t:
                times.append(t)
        if times:
            latest_observation_time = max(times)
    
    status, age_minutes = evaluate_freshness(
        source_type, latest_observation_time, fetched_at, is_cached, is_demo
    )
    
    return {
        "status": status.value,
        "latest_observation_time": latest_observation_time,
        "fetched_at": fetched_at,
        "age_minutes": round(age_minutes, 1) if age_minutes is not None else None,
        "record_count": len(records),
        "provider": provider,
    }
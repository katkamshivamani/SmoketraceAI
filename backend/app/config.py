"""Configuration settings for SmokeTrace backend."""
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Optional

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


@dataclass(frozen=True)
class Settings:
    """Application settings loaded from environment variables."""
    # Data mode: auto | live | demo
    data_mode: str = os.getenv("SMOKETRACE_DATA_MODE", "auto")
    
    # Search and scoring distances
    search_radius_km: float = float(os.getenv("SEARCH_RADIUS_KM", "75"))
    full_score_distance_km: float = float(os.getenv("FULL_SCORE_DISTANCE_KM", "10"))
    zero_score_distance_km: float = float(os.getenv("ZERO_SCORE_DISTANCE_KM", "50"))
    
    # Cache TTL
    cache_ttl_seconds: int = int(os.getenv("CACHE_TTL_SECONDS", "300"))
    
    # Upstream (Person 1/2) call timeout in seconds
    upstream_timeout_seconds: float = float(os.getenv("UPSTREAM_TIMEOUT_SECONDS", "10"))
    
    # CORS
    cors_origins: str = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000")
    
    # Default bounding box (India): west,south,east,north
    default_bbox: str = os.getenv("DEFAULT_BBOX", "68,6,98,36")
    
    # Default days
    default_days: int = int(os.getenv("DEFAULT_DAYS", "1"))
    
    # Freshness thresholds (hours)
    fire_live_hours: float = 3.0
    fire_delayed_hours: float = 24.0
    aq_live_hours: float = 2.0
    aq_delayed_hours: float = 24.0
    weather_live_hours: float = 3.0
    weather_delayed_hours: float = 6.0
    
    # Max clusters to fetch weather for
    max_clusters_weather: int = 15
    
    # Wind cache grid size (degrees)
    wind_cache_grid: float = 0.25
    
    # API keys (Person 1)
    nasa_firms_map_key: Optional[str] = os.getenv("NASA_FIRMS_MAP_KEY")
    openaq_api_key: Optional[str] = os.getenv("OPENAQ_API_KEY")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


def parse_bbox(bbox_str: str) -> tuple[float, float, float, float]:
    """Parse bbox string 'west,south,east,north' to tuple."""
    parts = [float(x.strip()) for x in bbox_str.split(",")]
    if len(parts) != 4:
        raise ValueError("bbox must be 'west,south,east,north'")
    west, south, east, north = parts
    if not (-180 <= west <= 180 and -180 <= east <= 180):
        raise ValueError("longitude out of range [-180, 180]")
    if not (-90 <= south <= 90 and -90 <= north <= 90):
        raise ValueError("latitude out of range [-90, 90]")
    if west >= east:
        raise ValueError("west must be < east")
    if south >= north:
        raise ValueError("south must be < north")
    return (west, south, east, north)
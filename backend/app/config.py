import os
from pathlib import Path
from typing import Tuple
from dotenv import load_dotenv

# Load environment variables from .env if present
env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=env_path)


class Settings:
    FIRMS_MAP_KEY: str = os.getenv("FIRMS_MAP_KEY", "").strip()
    OPENAQ_API_KEY: str = os.getenv("OPENAQ_API_KEY", "").strip()
    USE_MOCK_DATA: bool = os.getenv("USE_MOCK_DATA", "false").lower() in ("true", "1", "yes")

    # Default Bounding Box for India: West, South, East, North
    _raw_bbox = os.getenv("DEFAULT_BBOX", "68.0,6.0,98.0,36.0")
    try:
        parts = [float(x.strip()) for x in _raw_bbox.split(",")]
        if len(parts) == 4:
            DEFAULT_BBOX: Tuple[float, float, float, float] = (parts[0], parts[1], parts[2], parts[3])
        else:
            DEFAULT_BBOX = (68.0, 6.0, 98.0, 36.0)
    except ValueError:
        DEFAULT_BBOX = (68.0, 6.0, 98.0, 36.0)

    # Freshness Delay Thresholds (hours)
    FIRE_DELAY_THRESHOLD_HOURS: float = float(os.getenv("FIRE_DELAY_THRESHOLD_HOURS", "3.0"))
    AQ_DELAY_THRESHOLD_HOURS: float = float(os.getenv("AQ_DELAY_THRESHOLD_HOURS", "2.0"))
    WEATHER_DELAY_THRESHOLD_HOURS: float = float(os.getenv("WEATHER_DELAY_THRESHOLD_HOURS", "3.0"))

    # Cache TTLs (seconds)
    CACHE_TTL_FIRE_SEC: int = int(os.getenv("CACHE_TTL_FIRE_SEC", "600"))        # 10 min
    CACHE_TTL_AQ_SEC: int = int(os.getenv("CACHE_TTL_AQ_SEC", "600"))            # 10 min
    CACHE_TTL_WEATHER_SEC: int = int(os.getenv("CACHE_TTL_WEATHER_SEC", "1800"))   # 30 min

    # HTTP Client Settings
    HTTP_TIMEOUT_SEC: int = int(os.getenv("HTTP_TIMEOUT_SEC", "15"))
    MAX_RETRIES: int = int(os.getenv("MAX_RETRIES", "3"))
    BACKOFF_FACTOR: float = float(os.getenv("BACKOFF_FACTOR", "0.5"))

    # Directory Paths
    BASE_DIR: Path = Path(__file__).resolve().parent.parent
    CACHE_DIR: Path = BASE_DIR.parent / "datasets" / "cache"
    FIXTURES_DIR: Path = BASE_DIR / "app" / "fixtures"


settings = Settings()

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, TypeVar, Union
from pydantic import BaseModel

from app.config import settings

T = TypeVar("T", bound=BaseModel)

# Simple in-memory cache: { cache_key: (timestamp, data_dict) }
_in_memory_cache: Dict[str, tuple[float, Dict[str, Any]]] = {}


def _ensure_cache_dir() -> Path:
    cache_dir = settings.CACHE_DIR
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir


def _sanitize_key(key: str) -> str:
    """Sanitize key for filesystem path compatibility."""
    return "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in key)


def get_cached_data(key: str, ttl_seconds: int) -> Optional[Dict[str, Any]]:
    """
    Retrieve cached dict by key.
    Checks in-memory cache first (if within ttl_seconds).
    If not in memory or expired in memory, checks disk fallback.
    Returns None if cache is missing or invalid.
    """
    sanitized_key = _sanitize_key(key)
    now_ts = time.time()

    # 1. Check in-memory cache
    if sanitized_key in _in_memory_cache:
        cached_ts, cached_dict = _in_memory_cache[sanitized_key]
        if now_ts - cached_ts <= ttl_seconds:
            return cached_dict

    # 2. Check disk fallback
    cache_file = _ensure_cache_dir() / f"{sanitized_key}.json"
    if cache_file.exists():
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                cached_dict = json.load(f)

            mtime = cache_file.stat().st_mtime
            # Populate in-memory cache for fast subsequent access
            _in_memory_cache[sanitized_key] = (mtime, cached_dict)

            # Check TTL for normal fresh return
            if now_ts - mtime <= ttl_seconds:
                return cached_dict
            else:
                # Expired on disk, but keep cached_dict available for emergency fallback
                return cached_dict
        except Exception:
            return None

    return None


def set_cached_data(key: str, data_dict: Dict[str, Any]) -> None:
    """
    Store dict in in-memory cache and disk cache.
    """
    sanitized_key = _sanitize_key(key)
    now_ts = time.time()

    # Store in memory
    _in_memory_cache[sanitized_key] = (now_ts, data_dict)

    # Store on disk
    try:
        cache_dir = _ensure_cache_dir()
        cache_file = cache_dir / f"{sanitized_key}.json"
        
        # Make a temporary copy for writing to avoid partial writes
        temp_file = cache_dir / f"{sanitized_key}.tmp"
        with open(temp_file, "w", encoding="utf-8") as f:
            json.dump(data_dict, f, default=str, indent=2)
        temp_file.replace(cache_file)
    except Exception as e:
        # Logging or handling disk write errors silently to avoid failing pipeline
        pass


def clear_cache() -> None:
    """Clear in-memory cache and delete disk cache files."""
    global _in_memory_cache
    _in_memory_cache.clear()

    try:
        cache_dir = settings.CACHE_DIR
        if cache_dir.exists():
            for f in cache_dir.glob("*.json"):
                f.unlink(missing_ok=True)
    except Exception:
        pass

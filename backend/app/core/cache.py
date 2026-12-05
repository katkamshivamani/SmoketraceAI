"""Simple TTL cache for SmokeTrace backend."""
from __future__ import annotations

import time
import threading
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class CacheEntry:
    """Cache entry with value and expiry."""
    value: Any
    expires_at: float
    created_at: float = field(default_factory=time.time)


class TTLCache:
    """Thread-safe TTL cache with automatic cleanup."""
    
    def __init__(self, default_ttl: int = 300):
        self._cache: dict[str, CacheEntry] = {}
        self._lock = threading.RLock()
        self.default_ttl = default_ttl
    
    def _is_expired(self, entry: CacheEntry) -> bool:
        return time.time() > entry.expires_at
    
    def get(self, key: str) -> Optional[Any]:
        """Get value if not expired, else None."""
        with self._lock:
            entry = self._cache.get(key)
            if entry is None:
                return None
            if self._is_expired(entry):
                del self._cache[key]
                return None
            return entry.value
    
    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        """Set value with TTL."""
        with self._lock:
            ttl = ttl if ttl is not None else self.default_ttl
            self._cache[key] = CacheEntry(
                value=value,
                expires_at=time.time() + ttl,
            )
    
    def delete(self, key: str) -> bool:
        """Delete key if exists."""
        with self._lock:
            if key in self._cache:
                del self._cache[key]
                return True
            return False
    
    def clear(self) -> int:
        """Clear all entries, return count deleted."""
        with self._lock:
            count = len(self._cache)
            self._cache.clear()
            return count
    
    def cleanup_expired(self) -> int:
        """Remove expired entries, return count removed."""
        with self._lock:
            now = time.time()
            expired_keys = [
                k for k, v in self._cache.items() if now > v.expires_at
            ]
            for k in expired_keys:
                del self._cache[k]
            return len(expired_keys)
    
    def __contains__(self, key: str) -> bool:
        with self._lock:
            entry = self._cache.get(key)
            if entry is None:
                return False
            if self._is_expired(entry):
                del self._cache[key]
                return False
            return True
    
    def __len__(self) -> int:
        with self._lock:
            # Clean up expired first
            self.cleanup_expired()
            return len(self._cache)


# Global cache instance (initialized in main.py lifespan)
_cache: Optional[TTLCache] = None


def get_cache() -> TTLCache:
    """Get global cache instance."""
    global _cache
    if _cache is None:
        from app.config import get_settings
        _cache = TTLCache(default_ttl=get_settings().cache_ttl_seconds)
    return _cache


def set_cache(cache: TTLCache) -> None:
    """Set global cache instance (for testing)."""
    global _cache
    _cache = cache


def cache_key(*parts: Any) -> str:
    """Generate cache key from parts."""
    return "|".join(str(p) for p in parts)
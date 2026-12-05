"""Registry for finding Person 1/2 functions with fallbacks."""
from __future__ import annotations

import asyncio
import concurrent.futures
import importlib
import inspect
import logging
from dataclasses import dataclass
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)


def _run_maybe_awaitable(func: Callable, *args: Any, **kwargs: Any) -> Any:
    """Call func, resolving coroutine results.

    Person 1 modules may expose `async def` fetchers (httpx-based).
    This runs the coroutine to completion. Must be called from a worker
    thread (no running event loop), which is how routes/pipeline invoke it.
    """
    result = func(*args, **kwargs)
    if inspect.isawaitable(result):
        return asyncio.run(_await(result))
    return result


async def _await(awaitable: Any) -> Any:
    return await awaitable


@dataclass(frozen=True)
class FunctionSpec:
    """Specification for a function to find."""
    module_path: str
    candidate_names: list[str]
    description: str
    alternate_module_paths: tuple[str, ...] = ()


# Function specifications (in order of preference)
FUNCTION_SPECS = {
    "fires": FunctionSpec(
        module_path="app.services.firms",
        candidate_names=[
            "get_fire_detections",
            "fetch_fire_detections",
            "fetch_fires",
            "get_fires",
        ],
        description="Fire detections from NASA FIRMS",
    ),
    "air_quality": FunctionSpec(
        module_path="app.services.openaq",
        candidate_names=[
            "get_air_quality",
            "fetch_air_quality",
            "get_stations",
            "fetch_latest",
        ],
        description="Air quality from OpenAQ",
    ),
    "weather": FunctionSpec(
        module_path="app.services.weather",
        candidate_names=[
            "get_weather",
            "fetch_weather",
            "get_wind",
            "fetch_current_weather",
        ],
        description="Weather from Open-Meteo",
    ),
    "fire_clustering": FunctionSpec(
        module_path="app.ml.fire_clustering",
        candidate_names=[
            "detect_fire_clusters",
            "cluster_fires",
            "run_dbscan",
            "cluster_fire_detections",
            "get_clusters",
        ],
        description="DBSCAN fire clustering",
    ),
    "anomaly_detection": FunctionSpec(
        module_path="app.ml.aq_anomaly_detection",
        candidate_names=[
            "detect_air_quality_anomalies",
            "detect_anomalies",
            "run_isolation_forest",
            "score_air_quality",
            "get_anomalies",
        ],
        description="Isolation Forest anomaly detection",
        alternate_module_paths=("app.ml.anomaly_detection",),
    ),
}


class Registry:
    """Function registry with lazy loading and fallback tracking."""
    
    def __init__(self):
        self._functions: dict[str, Optional[Callable]] = {}
        self._sources: dict[str, str] = {}  # function_key -> "person1"|"person2"|"fallback"|"unavailable"
        self._loaded = False
    
    def load(self) -> dict[str, str]:
        """Load all functions, return dict of function_key -> source."""
        if self._loaded:
            return self._sources.copy()
        
        for key, spec in FUNCTION_SPECS.items():
            func = self._find_function(spec)
            self._functions[key] = func
            if func is not None:
                if key in ("fires", "air_quality", "weather"):
                    self._sources[key] = "person1"
                else:
                    self._sources[key] = "person2"
                logger.info(f"Found {key}: {spec.module_path}.{func.__name__}")
            else:
                self._sources[key] = "unavailable"
                logger.warning(f"Function not found for {key} ({spec.description})")
        
        self._loaded = True
        return self._sources.copy()
    
    def _find_function(self, spec: FunctionSpec) -> Optional[Callable]:
        """Try to import and find function from candidates."""
        for module_path in (spec.module_path, *spec.alternate_module_paths):
            try:
                module = importlib.import_module(module_path)
            except ImportError as e:
                logger.debug(f"Module {module_path} not found: {e}")
                continue
            except Exception as e:
                # A teammate module can exist but fail during import (missing env
                # var, broken optional dependency, etc.). Never take the API down.
                logger.warning(f"Module {module_path} failed to import: {e}")
                continue
            
            for name in spec.candidate_names:
                func = getattr(module, name, None)
                if callable(func):
                    return func
        
        return None
    
    def get(self, key: str) -> Optional[Callable]:
        """Get function by key, loading if needed."""
        if not self._loaded:
            self.load()
        return self._functions.get(key)
    
    def get_source(self, key: str) -> str:
        """Get source of function (person1|person2|fallback|unavailable)."""
        if not self._loaded:
            self.load()
        return self._sources.get(key, "unavailable")
    
    def describe(self) -> dict[str, str]:
        """Get description of all loaded functions for logging."""
        if not self._loaded:
            self.load()
        result = {}
        for key, spec in FUNCTION_SPECS.items():
            func = self._functions.get(key)
            source = self._sources.get(key, "unavailable")
            if func:
                result[key] = f"{source}:{spec.module_path}.{func.__name__}"
            else:
                result[key] = f"{source}:not_found"
        return result
    
    @staticmethod
    def _adapt_args(key: str, func: Callable, args: tuple) -> tuple:
        """Adapt our generic call signature to a teammate's signature.

        Person 1's ``get_weather(points)`` takes a list of coordinate pairs,
        while our pipeline/route naturally has ``(lat, lon)``. Detect the
        parameter name instead of guessing by module name.
        """
        if key != "weather" or len(args) < 2:
            return args
        if not all(
            isinstance(value, (int, float)) and not isinstance(value, bool)
            for value in args[:2]
        ):
            return args
        try:
            parameters = inspect.signature(func).parameters
        except (TypeError, ValueError):
            return args
        if "points" in parameters:
            return ([(float(args[0]), float(args[1]))],) + tuple(args[2:])
        return args

    def call_with_timeout(
        self,
        key: str,
        *args,
        timeout: float = 10.0,
        **kwargs
    ) -> Any:
        """Call a Person 1/2 function with a best-effort timeout.

        Supports sync and async callables. On timeout the request returns
        immediately; the worker thread is abandoned (Python cannot kill
        threads) but does not block the HTTP response.
        """
        func = self.get(key)
        if func is None:
            raise RuntimeError(f"No function registered for {key}")
        
        args = self._adapt_args(key, func, args)
        
        executor = concurrent.futures.ThreadPoolExecutor(
            max_workers=1, thread_name_prefix=f"upstream-{key}"
        )
        try:
            future = executor.submit(_run_maybe_awaitable, func, *args, **kwargs)
            try:
                return future.result(timeout=timeout)
            except concurrent.futures.TimeoutError:
                future.cancel()
                raise TimeoutError(f"Function {key} timed out after {timeout}s")
        finally:
            # Never wait on a hung upstream call
            executor.shutdown(wait=False, cancel_futures=True)


# Global registry instance
_registry: Optional[Registry] = None


def get_registry() -> Registry:
    """Get global registry instance."""
    global _registry
    if _registry is None:
        _registry = Registry()
    return _registry


def set_registry(registry: Registry) -> None:
    """Set global registry (for testing)."""
    global _registry
    _registry = registry
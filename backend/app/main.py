"""SmokeTrace AI Backend - FastAPI application."""
from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from app.config import get_settings
from app.core.cache import get_cache, set_cache, TTLCache
from app.integration.registry import get_registry, set_registry
from app.routes import system, data, incidents

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan - startup and shutdown."""
    # Startup
    logger.info("Starting SmokeTrace AI Backend")
    app.state.start_time = time.time()
    
    # Initialize cache
    settings = get_settings()
    cache = TTLCache(default_ttl=settings.cache_ttl_seconds)
    set_cache(cache)
    logger.info(f"Cache initialized with TTL={settings.cache_ttl_seconds}s")
    
    # Initialize registry and log found functions
    registry = get_registry()
    registry.load()
    descriptions = registry.describe()
    for key, desc in descriptions.items():
        logger.info(f"  {key}: {desc}")
    
    # Set registry in app state for access
    app.state.registry = registry
    set_registry(registry)
    
    yield
    
    # Shutdown
    logger.info("Shutting down SmokeTrace AI Backend")


def create_app() -> FastAPI:
    """Create and configure FastAPI application."""
    settings = get_settings()
    
    app = FastAPI(
        title="SmokeTrace AI Backend",
        description="Fire-smoke pollution incident detection API",
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    
    # CORS
    cors_origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    cors_origins.extend([
        "https://*.vercel.app",
    ])
    
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_origin_regex=r"https://.*\.vercel\.app",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Global exception handler
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        logger.exception(f"Unhandled exception: {exc}")
        
        from datetime import datetime, timezone
        from app.schemas import Meta, DataMode, SourceFreshness, IntegrationInfo, IntegrationSource
        
        meta = Meta(
            generated_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            data_mode=DataMode.AUTO,
            sources={},
            integration=IntegrationInfo(
                fire_clustering=IntegrationSource.UNAVAILABLE,
                anomaly_detection=IntegrationSource.UNAVAILABLE,
                fires=IntegrationSource.UNAVAILABLE,
                air_quality=IntegrationSource.UNAVAILABLE,
                weather=IntegrationSource.UNAVAILABLE,
            ),
            warnings=[f"Internal error: {type(exc).__name__}"],
            disclaimer="Investigation-support only. Potential relationships are not proof of causation.",
        )
        
        return JSONResponse(
            status_code=500,
            content={"data": None, "meta": meta.model_dump()},
        )
    
    @app.exception_handler(ValidationError)
    async def validation_exception_handler(request: Request, exc: ValidationError):
        logger.warning(f"Validation error: {exc}")
        
        from datetime import datetime, timezone
        from app.schemas import Meta, DataMode, IntegrationInfo, IntegrationSource
        
        meta = Meta(
            generated_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            data_mode=DataMode.AUTO,
            sources={},
            integration=IntegrationInfo(
                fire_clustering=IntegrationSource.UNAVAILABLE,
                anomaly_detection=IntegrationSource.UNAVAILABLE,
                fires=IntegrationSource.UNAVAILABLE,
                air_quality=IntegrationSource.UNAVAILABLE,
                weather=IntegrationSource.UNAVAILABLE,
            ),
            warnings=[f"Invalid request: {exc}"],
            disclaimer="Investigation-support only. Potential relationships are not proof of causation.",
        )
        
        return JSONResponse(
            status_code=422,
            content={"data": None, "meta": meta.model_dump()},
        )
    
    # Include routers
    app.include_router(system.router)
    app.include_router(data.router)
    app.include_router(incidents.router)
    
    # Root endpoint
    @app.get("/", response_model_exclude_none=False)
    async def root():
        return {
            "name": "SmokeTrace AI Backend",
            "version": "1.0.0",
            "docs": "/docs",
            "health": "/api/health",
        }
    
    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
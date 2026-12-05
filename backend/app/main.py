"""
SmokeTrace AI - Main FastAPI Application
Minimal app with CORS for hackathon, includes data integration router.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routes import data as data_routes


app = FastAPI(
    title="SmokeTrace AI - Data Integration API",
    description="Environmental monitoring API connecting satellite fire detections, air quality, and weather data.",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS: Allow all origins for hackathon demo
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include data integration router
app.include_router(data_routes.router)


@app.get("/")
def root():
    return {
        "name": "SmokeTrace AI Data Integration API",
        "version": "0.1.0",
        "status": "running",
        "docs": "/docs",
        "health": "/api/data/health",
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)

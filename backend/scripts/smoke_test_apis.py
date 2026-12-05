#!/usr/bin/env python3
"""
Smoke test script to verify all three API integrations are working.
Run with: python -m backend.scripts.smoke_test_apis
"""

import sys
import os
from datetime import datetime, timezone

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.config import settings
from app.services.firms import get_fires
from app.services.openaq import get_air_quality, list_stations
from app.services.weather import get_weather


def print_header(title: str) -> None:
    print(f"\n{'='*60}")
    print(f"  {title}")
    print(f"{'='*60}")


def print_result(source: str, result) -> bool:
    """Print result summary and return True if successful."""
    meta = result.meta
    print(f"\n  Source: {source}")
    print(f"  Status: {meta.status}")
    print(f"  Fetched at: {meta.fetched_at.isoformat()}")
    print(f"  Records: {meta.record_count}")
    print(f"  Dropped: {meta.dropped_count}")
    print(f"  Newest obs: {meta.newest_observation_time.isoformat() if meta.newest_observation_time else 'N/A'}")
    print(f"  Age (min): {meta.age_minutes if meta.age_minutes is not None else 'N/A'}")
    if meta.warnings:
        print(f"  Warnings: {len(meta.warnings)}")
        for w in meta.warnings[:3]:
            print(f"    - {w}")
    if meta.error:
        print(f"  Error: {meta.error}")
    if meta.message:
        print(f"  Message: {meta.message}")
    
    return meta.status in ("live", "delayed", "cached", "mock")


def main() -> int:
    print(f"SmokeTrace AI - API Smoke Test")
    print(f"Timestamp: {datetime.now(timezone.utc).isoformat()}")
    print(f"Mock Mode: {settings.USE_MOCK_DATA}")
    print(f"Default BBOX: {settings.DEFAULT_BBOX}")

    exit_code = 0
    bbox = settings.DEFAULT_BBOX

    # Test FIRMS
    print_header("NASA FIRMS - Satellite Fire Detections")
    if not settings.FIRMS_MAP_KEY and not settings.USE_MOCK_DATA:
        print("  SKIPPED: FIRMS_MAP_KEY not set and not in mock mode")
        print("  Set FIRMS_MAP_KEY in .env or USE_MOCK_DATA=true")
        exit_code = 1
    else:
        try:
            firms_res = get_fires(bbox=bbox, days=1)
            if not print_result("NASA_FIRMS", firms_res):
                exit_code = 1
        except Exception as e:
            print(f"  EXCEPTION: {e}")
            exit_code = 1

    # Test OpenAQ
    print_header("OpenAQ - Ground Air Quality")
    if not settings.OPENAQ_API_KEY and not settings.USE_MOCK_DATA:
        print("  SKIPPED: OPENAQ_API_KEY not set and not in mock mode")
        print("  Set OPENAQ_API_KEY in .env or USE_MOCK_DATA=true")
        exit_code = 1
    else:
        try:
            aq_res = get_air_quality(bbox=bbox)
            if not print_result("OpenAQ", aq_res):
                exit_code = 1
            
            # Also test station listing
            print("\n  Listing Indian stations with recent PM data...")
            stations = list_stations(bbox=bbox)
            print(f"  Found {len(stations)} stations with PM2.5/PM10 data:")
            for s in stations[:5]:
                print(f"    - {s['id']}: {s['name']} ({s['latitude']:.4f}, {s['longitude']:.4f}) params={s['parameters']}")
            if len(stations) > 5:
                print(f"    ... and {len(stations) - 5} more")
        except Exception as e:
            print(f"  EXCEPTION: {e}")
            exit_code = 1

    # Test Open-Meteo
    print_header("Open-Meteo - Weather & Wind")
    try:
        center_lat = (bbox[0] + bbox[2]) / 2
        center_lon = (bbox[1] + bbox[3]) / 2
        weather_res = get_weather(points=[(center_lat, center_lon)])
        if not print_result("Open-Meteo", weather_res):
            exit_code = 1
    except Exception as e:
        print(f"  EXCEPTION: {e}")
        exit_code = 1

    # Summary
    print_header("SUMMARY")
    if exit_code == 0:
        print("  ALL TESTS PASSED")
    else:
        print("  SOME TESTS FAILED - Check configuration and network")
    
    return exit_code


if __name__ == "__main__":
    sys.exit(main())

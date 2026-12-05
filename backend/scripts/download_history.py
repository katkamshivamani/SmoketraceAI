#!/usr/bin/env python3
"""
Download historical data for ML training (Person 2).
Saves FIRMS, OpenAQ, and Open-Meteo historical data to datasets/ as CSV files.

Usage:
  python -m backend.scripts.download_history --help
  python -m backend.scripts.download_history --firms --bbox 68,6,98,36 --days 30
  python -m backend.scripts.download_history --openaq --bbox 68,6,98,36 --days 30
  python -m backend.scripts.download_history --weather --lat 12.97 --lon 77.59 --start 2026-01-01 --end 2026-12-05
  python -m backend.scripts.download_history --all --bbox 68,6,98,36 --days 30
"""

import argparse
import sys
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Tuple

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pandas as pd

from app.config import settings
from app.services.firms import get_fires
from app.services.openaq import get_air_quality, list_stations
from app.services.weather import get_weather, get_historical_weather


def ensure_datasets_dir() -> Path:
    """Create datasets directory if it doesn't exist."""
    base_dir = Path(__file__).resolve().parent.parent.parent
    datasets_dir = base_dir / "datasets"
    datasets_dir.mkdir(parents=True, exist_ok=True)
    return datasets_dir


def download_firms_history(
    bbox: Tuple[float, float, float, float],
    days: int,
    source: str = "VIIRS_NOAA20_NRT",
) -> Path:
    """Download FIRMS historical fire data and save as CSV."""
    print(f"Downloading FIRMS data: bbox={bbox}, days={days}, source={source}")
    
    result = get_fires(bbox=bbox, days=days, source=source)
    
    if not result.records:
        print(f"  No records returned. Status: {result.meta.status}")
        if result.meta.error:
            print(f"  Error: {result.meta.error}")
        return None
    
    df = result.to_dataframe()
    
    # Flatten raw dict for CSV export
    if 'raw' in df.columns:
        raw_df = pd.json_normalize(df['raw'])
        raw_df.columns = [f"raw_{c}" for c in raw_df.columns]
        df = pd.concat([df.drop(columns=['raw']), raw_df], axis=1)
    
    # Save CSV
    datasets_dir = ensure_datasets_dir()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = datasets_dir / f"firms_history_{source}_{days}d_{timestamp}.csv"
    
    df.to_csv(filename, index=False)
    print(f"  Saved {len(df)} records to {filename}")
    return filename


def download_openaq_history(
    bbox: Tuple[float, float, float, float],
    days: int,
    parameters: Tuple[str, ...] = ("pm25", "pm10"),
) -> Path:
    """Download OpenAQ historical measurements and save as CSV."""
    print(f"Downloading OpenAQ data: bbox={bbox}, params={parameters}")
    
    # Note: OpenAQ v3 /latest endpoint only returns most recent measurement per sensor.
    # For true historical data, we'd need to use /v3/locations/{id}/measurements
    # which requires pagination and is not implemented in our service yet.
    # This function fetches current latest readings from all stations in bbox.
    
    result = get_air_quality(bbox=bbox, parameters=parameters, max_age_hours=24*days)
    
    if not result.records:
        print(f"  No records returned. Status: {result.meta.status}")
        if result.meta.error:
            print(f"  Error: {result.meta.error}")
        return None
    
    df = result.to_dataframe()
    
    # Flatten provider_ids and raw
    if 'provider_ids' in df.columns:
        prov_df = pd.json_normalize(df['provider_ids'])
        prov_df.columns = [f"prov_{c}" for c in prov_df.columns]
        df = pd.concat([df.drop(columns=['provider_ids']), prov_df], axis=1)
    
    if 'raw' in df.columns:
        raw_df = pd.json_normalize(df['raw'])
        raw_df.columns = [f"raw_{c}" for c in raw_df.columns]
        df = pd.concat([df.drop(columns=['raw']), raw_df], axis=1)
    
    datasets_dir = ensure_datasets_dir()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = datasets_dir / f"openaq_history_{'_'.join(parameters)}_{days}d_{timestamp}.csv"
    
    df.to_csv(filename, index=False)
    print(f"  Saved {len(df)} records to {filename}")
    return filename


def download_weather_history(
    lat: float,
    lon: float,
    start_date: str,
    end_date: str,
) -> Path:
    """Download Open-Meteo historical weather and save as CSV."""
    print(f"Downloading Weather history: lat={lat}, lon={lon}, {start_date} to {end_date}")
    
    result = get_historical_weather(lat=lat, lon=lon, start_date=start_date, end_date=end_date)
    
    if not result.records:
        print(f"  No records returned. Status: {result.meta.status}")
        if result.meta.error:
            print(f"  Error: {result.meta.error}")
        return None
    
    df = result.to_dataframe()
    
    # Flatten raw
    if 'raw' in df.columns:
        raw_df = pd.json_normalize(df['raw'])
        raw_df.columns = [f"raw_{c}" for c in raw_df.columns]
        df = pd.concat([df.drop(columns=['raw']), raw_df], axis=1)
    
    datasets_dir = ensure_datasets_dir()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = datasets_dir / f"weather_history_{lat:.4f}_{lon:.4f}_{start_date}_{end_date}_{timestamp}.csv"
    
    df.to_csv(filename, index=False)
    print(f"  Saved {len(df)} hourly records to {filename}")
    return filename


def parse_bbox(bbox_str: str) -> Tuple[float, float, float, float]:
    parts = [float(x.strip()) for x in bbox_str.split(",")]
    if len(parts) != 4:
        raise ValueError("BBOX must contain exactly 4 comma-separated values: west,south,east,north")
    return parts[0], parts[1], parts[2], parts[3]


def main():
    parser = argparse.ArgumentParser(description="Download historical data for SmokeTrace AI ML training")
    
    parser.add_argument("--firms", action="store_true", help="Download FIRMS fire data")
    parser.add_argument("--openaq", action="store_true", help="Download OpenAQ air quality data")
    parser.add_argument("--weather", action="store_true", help="Download Open-Meteo weather data")
    parser.add_argument("--all", action="store_true", help="Download all three data sources")
    
    parser.add_argument("--bbox", default="68,6,98,36", help="Bounding box as 'west,south,east,north' (default: India)")
    parser.add_argument("--days", type=int, default=30, help="Number of days of history (default: 30)")
    parser.add_argument("--source", default="VIIRS_NOAA20_NRT", help="FIRMS source (default: VIIRS_NOAA20_NRT)")
    parser.add_argument("--parameters", default="pm25,pm10", help="OpenAQ parameters comma-separated (default: pm25,pm10)")
    
    parser.add_argument("--lat", type=float, default=12.9716, help="Latitude for weather (default: Bengaluru)")
    parser.add_argument("--lon", type=float, default=77.5946, help="Longitude for weather (default: Bengaluru)")
    parser.add_argument("--start", help="Start date for weather history (YYYY-MM-DD)")
    parser.add_argument("--end", help="End date for weather history (YYYY-MM-DD)")
    
    args = parser.parse_args()
    
    if not (args.firms or args.openaq or args.weather or args.all):
        parser.error("At least one of --firms, --openaq, --weather, or --all must be specified")
    
    if args.all:
        args.firms = True
        args.openaq = True
        args.weather = True
    
    bbox = parse_bbox(args.bbox)
    params = tuple(p.strip() for p in args.parameters.split(","))
    
    # Default weather date range: last 30 days
    if not args.start:
        args.start = (datetime.now(timezone.utc) - timedelta(days=args.days)).strftime("%Y-%m-%d")
    if not args.end:
        args.end = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    
    print(f"SmokeTrace AI - Historical Data Download")
    print(f"Output directory: {ensure_datasets_dir()}")
    print(f"Timestamp: {datetime.now(timezone.utc).isoformat()}")
    print()
    
    if args.firms:
        download_firms_history(bbox, args.days, args.source)
        print()
    
    if args.openaq:
        download_openaq_history(bbox, args.days, params)
        print()
    
    if args.weather:
        download_weather_history(args.lat, args.lon, args.start, args.end)
        print()
    
    print("Done!")


if __name__ == "__main__":
    main()

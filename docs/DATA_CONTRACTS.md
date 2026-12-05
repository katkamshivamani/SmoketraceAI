# SmokeTrace AI - Data Contracts & Integration Specification

This document defines the standardized data schemas, Python service API signatures, and FastAPI HTTP endpoints provided by **Person 1 (Data Integration)** for consumption by:
- **Person 2 (Machine Learning)**: DBSCAN fire clustering & Isolation Forest AQ anomaly detection
- **Person 3 (Backend & Geospatial Risk)**: Distance/time/wind alignment, priority scoring & incident engine
- **Person 4 (Frontend)**: React + Leaflet interactive dashboard

---

## 1. Overview & Data Philosophy

1. **Timezone Uniformity**: All timestamps (`observation_time`, `fetched_at`, `generated_at`) are stored and transmitted as **ISO 8601 strings in UTC timezone** (e.g., `2026-12-05T09:00:00Z`). Datasets converted to pandas DataFrames have tz-aware `datetime64[ns, UTC]` columns.
2. **Provenance Preservation**: Original raw response dictionaries are retained under the `.raw` attribute for debugging and auditability.
3. **Data Freshness & Status**: Every fetch result includes metadata with status flag:
   - `live`: Real-time data fetched from provider within normal age thresholds.
   - `delayed`: Live data retrieved, but timestamp is older than threshold (Fires > 3h, AQ > 2h, Weather > 3h).
   - `cached`: Live request failed, served from local disk/memory cache.
   - `unavailable`: Live request failed, no cache available; returns empty list with error/warning details (HTTP 200).
   - `mock`: Synthetic demo fixture data (`USE_MOCK_DATA=true`).
   - `historical`: Archived historical data fetched for training/testing.
4. **Wind Direction Conventions**:
   - `wind_direction_10m`: Meteorological direction **FROM which** the wind blows (0–360°).
   - `wind_toward_deg`: Derived direction **TOWARD which** the wind blows (`(wind_direction_10m + 180) % 360`).
5. **No Fake Zeroes**: Missing air quality or fire values are **never converted to 0.0**. Invalid/out-of-range coordinates or values are dropped with count recorded in `dropped_count` and reasons in `warnings`.

---

## 2. Standardized Pydantic Schemas

### 2.1 FireRecord
Represents a single satellite thermal anomaly / active fire detection.

```json
{
  "source": "NASA_FIRMS",
  "latitude": 12.9716,
  "longitude": 77.5946,
  "observation_time": "2026-12-05T08:30:00Z",
  "frp": 14.2,
  "confidence": "nominal",
  "confidence_raw": 65,
  "satellite": "NOAA-20",
  "instrument": "VIIRS",
  "daynight": "D",
  "raw": {
    "bright_ti4": 325.4,
    "scan": 0.4,
    "track": 0.4,
    "acq_date": "2026-12-05",
    "acq_time": "0830"
  }
}
```

*Fields*:
- `source` (str): Provider feed name (`NASA_FIRMS`, `VIIRS_NOAA20_NRT`, etc.)
- `latitude` (float): [-90.0, 90.0]
- `longitude` (float): [-180.0, 180.0]
- `observation_time` (ISO8601 UTC string / datetime): Time of satellite overpass
- `frp` (float | null): Fire Radiative Power in Megawatts (MW)
- `confidence` (str): Normalized string (`low` | `nominal` | `high`)
- `confidence_raw` (str | int | float | null): Original provider confidence rating (e.g. `l`, `n`, `h` for VIIRS or `0..100` for MODIS)
- `satellite` (str | null): e.g., `NOAA-20`, `Suomi-NPP`, `Aqua`, `Terra`
- `instrument` (str | null): e.g., `VIIRS`, `MODIS`
- `daynight` (str | null): `D` (Day) or `N` (Night)
- `raw` (dict): Unmodified record dictionary from NASA FIRMS API

---

### 2.2 AirQualityRecord
Represents a ground station pollutant measurement.

```json
{
  "source": "OpenAQ",
  "station_id": "openaq-in-3841",
  "station_name": "Bengaluru Silk Board CPCB",
  "latitude": 12.9172,
  "longitude": 77.6228,
  "parameter": "pm25",
  "value": 145.5,
  "unit": "ug/m3",
  "observation_time": "2026-12-05T09:00:00Z",
  "fetched_at": "2026-12-05T09:15:00Z",
  "provider_ids": {
    "location_id": 3841,
    "sensor_id": 10243
  },
  "raw": {}
}
```

*Fields*:
- `source` (str): `OpenAQ`
- `station_id` (str): Unique station ID
- `station_name` (str | null): Human-readable location name
- `latitude` (float), `longitude` (float): WGS84 coordinates
- `parameter` (str): `pm25` or `pm10`
- `value` (float): Concentration reading
- `unit` (str): `ug/m3` (normalized)
- `observation_time` (ISO8601 UTC): Sensor reading timestamp
- `fetched_at` (ISO8601 UTC): Application fetch timestamp
- `provider_ids` (dict): `{"location_id": ..., "sensor_id": ...}`

---

### 2.3 WeatherRecord
Represents surface weather observations / model forecasts at a specific coordinate.

```json
{
  "source": "Open-Meteo",
  "latitude": 12.9716,
  "longitude": 77.5946,
  "wind_speed_10m": 12.5,
  "wind_direction_10m": 240.0,
  "wind_toward_deg": 60.0,
  "temperature_2m": 28.4,
  "precipitation": 0.0,
  "observation_time": "2026-12-05T09:00:00Z",
  "fetched_at": "2026-12-05T09:15:00Z",
  "hourly": [
    {
      "time": "2026-12-05T08:00:00Z",
      "wind_speed_10m": 11.2,
      "wind_direction_10m": 235.0,
      "temperature_2m": 27.5
    }
  ],
  "raw": {}
}
```

*Fields*:
- `source` (str): `Open-Meteo`
- `latitude` (float), `longitude` (float): Coordinate requested
- `wind_speed_10m` (float): Wind speed at 10 meters in km/h
- `wind_direction_10m` (float): Meteorological wind direction (0–360°, FROM which wind blows)
- `wind_toward_deg` (float): Derived direction (0–360°, TOWARD which wind blows)
- `temperature_2m` (float | null): Temperature in °C
- `precipitation` (float | null): Precipitation in mm
- `observation_time` (ISO8601 UTC): Open-Meteo forecast/model timestamp
- `fetched_at` (ISO8601 UTC): Application fetch timestamp
- `hourly` (list[dict] | null): Optional multi-hour time-series data

---

### 2.4 SourceMeta & FetchResult Envelope
Every API response and service call returns a `FetchResult` generic envelope containing `.records` and `.meta`.

```json
{
  "records": [ ... ],
  "meta": {
    "source": "NASA_FIRMS",
    "fetched_at": "2026-12-05T09:15:00Z",
    "status": "live",
    "newest_observation_time": "2026-12-05T08:30:00Z",
    "age_minutes": 45.0,
    "record_count": 12,
    "dropped_count": 1,
    "warnings": ["Dropped 1 record due to invalid negative coordinate"],
    "error": null,
    "message": "Data retrieved successfully"
  }
}
```

---

### 2.5 DataSnapshot
Combined unified payload for frontend and backend incident engine.

```json
{
  "bbox": [68.0, 6.0, 98.0, 36.0],
  "fires": { "records": [...], "meta": {...} },
  "air_quality": { "records": [...], "meta": {...} },
  "weather": { "records": [...], "meta": {...} },
  "generated_at": "2026-12-05T09:15:00Z"
}
```

---

## 3. Python Service Functions (For Person 2 & Person 3)

Import path: `backend.app.services`

```python
from app.services.ingestion import (
    get_snapshot,
    fires_df,
    air_quality_df,
    weather_df,
)
from app.services.firms import get_fires
from app.services.openaq import get_air_quality, list_stations
from app.services.weather import get_weather, get_historical_weather
```

### 3.1 `get_snapshot(bbox=(west, south, east, north), days=1) -> DataSnapshot`
Main entry point for Person 3 & 4. Concurrently fetches fires and AQ within `bbox`, then fetches Open-Meteo weather for station locations and fire centroids.

### 3.2 `fires_df(bbox=(west, south, east, north), days=1) -> pd.DataFrame`
Returns pandas DataFrame of fire records with columns:
`['source', 'latitude', 'longitude', 'observation_time', 'frp', 'confidence', 'confidence_raw', 'satellite', 'instrument', 'daynight', 'raw']`
`observation_time` is tz-aware UTC `datetime64[ns, UTC]`.

### 3.3 `air_quality_df(bbox=(west, south, east, north), parameters=("pm25", "pm10")) -> pd.DataFrame`
Returns pandas DataFrame of air quality records with columns:
`['source', 'station_id', 'station_name', 'latitude', 'longitude', 'parameter', 'value', 'unit', 'observation_time', 'fetched_at', 'provider_ids', 'raw']`

### 3.4 `weather_df(points=[(lat, lon), ...]) -> pd.DataFrame`
Returns pandas DataFrame of weather records for requested points with columns:
`['source', 'latitude', 'longitude', 'wind_speed_10m', 'wind_direction_10m', 'wind_toward_deg', 'temperature_2m', 'precipitation', 'observation_time', 'fetched_at', 'raw']`

### 3.5 `get_historical_weather(lat, lon, start_date, end_date) -> FetchResult[WeatherRecord]`
Used by Person 2 to train models on historical weather. Dates formatted `YYYY-MM-DD`.

---

## 4. FastAPI HTTP Endpoints (Prefix `/api/data`)

| Endpoint | Method | Query Parameters | Description |
|---|---|---|---|
| `/api/data/health` | GET | None | Config status (keys set/missing, mock mode flag, last fetch times) |
| `/api/data/fires` | GET | `bbox=w,s,e,n&days=1&source=VIIRS_NOAA20_NRT` | Fire detections (`FetchResult[FireRecord]`). `days` is 1–30; values >5 are auto-chunked into 5-day API blocks. |
| `/api/data/air-quality` | GET | `bbox=w,s,e,n&parameter=pm25` | AQ station measurements (`FetchResult[AirQualityRecord]`) |
| `/api/data/stations` | GET | `bbox=w,s,e,n` | AQ station list & metadata |
| `/api/data/weather` | GET | `lat=12.97&lon=77.59` | Single point weather (`FetchResult[WeatherRecord]`) |
| `/api/data/weather` | POST | Body: `{"points": [{"lat": 12.97, "lon": 77.59}]}` | Batch weather for multiple coordinates |
| `/api/data/snapshot` | GET | `bbox=w,s,e,n&days=1` | Unified snapshot for frontend & risk engine |
| `/api/data/freshness` | GET | None | Metadata status per source for UI badges |

*Error Handling Strategy*: API data-source failures (e.g. rate limits, network outages) return **HTTP 200** with `records: []` and `meta.status = "unavailable"`, populated with `meta.error` and `meta.warnings`. Invalid query parameter formats (e.g., malformed bbox strings) return **HTTP 400 Bad Request**.

*FIRMS Day-Range Note*: The NASA FIRMS area API hard-caps `DAY_RANGE` at 5 days per request (`1..5`). For `days > 5`, `get_fires()` transparently chunks the window into ≤5-day blocks using the `DATE` parameter and concatenates results. Requests with `days <= 5` issue a single call.

---

## 5. Mock / Demo Mode

Set `USE_MOCK_DATA=true` in `.env` to enable synthetic offline data.
Mock data generates:
- **Bengaluru Hotspot Scenario**: ~10 clustered fire points near Doddaballapura/Bengaluru rural.
- **Spiked AQ Station**: `openaq-in-bengaluru-central` PM2.5 = 148.5 µg/m³.
- **Normal AQ Stations**: 2 nearby stations reporting ~25–32 µg/m³.
- **Missing AQ Station**: 1 station marked stale/delayed (no data for 12h).
- **Aligned Wind**: Wind direction 240° (wind blowing FROM fire region TOWARD spiked station at 60°).
- **7-day Station History**: Hourly PM2.5 synthetic time-series for Isolation Forest baseline testing.

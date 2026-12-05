# SmokeTrace AI — Person 3 Integration Contracts

This document defines the exact interfaces between Person 3 (Backend & Geospatial Intelligence) and Person 1 (Data Ingestion) / Person 2 (ML). Share this with teammates so everyone builds to the same contract.

---

## 1. Overview

| Component | Owner | Responsibility |
|-----------|-------|----------------|
| `app/services/firms.py` | Person 1 | Fetch NASA FIRMS fire detections |
| `app/services/openaq.py` | Person 1 | Fetch OpenAQ air quality readings |
| `app/services/weather.py` | Person 1 | Fetch Open-Meteo weather/wind |
| `app/ml/fire_clustering.py` | Person 2 | DBSCAN clustering of fire detections |
| `app/ml/anomaly_detection.py` | Person 2 | Isolation Forest anomaly detection on AQ |
| **Person 3 modules** | **Person 3** | Geospatial pairing, wind alignment, priority scoring, FastAPI |

**Person 3 never calls external APIs directly** — all external access goes through Person 1/2 functions.

---

## 2. Person 1 Contracts (Data Ingestion)

### 2.1 Fire Detections

**Module:** `app.services.firms`

**Function names (try in order):**
- `get_fire_detections`
- `fetch_fire_detections`
- `fetch_fires`
- `get_fires`

**Signature:**
```python
def get_fire_detections(bbox: str | tuple, days: int) -> list[dict]:
    """
    Args:
        bbox: "west,south,east,north" or (west, south, east, north)
        days: Number of days of historical data to fetch (1-10)
    
    Returns:
        List of fire detection records (see schema below)
    """
```

**Record schema (required fields):**
```json
{
  "source": "NASA_FIRMS",
  "latitude": 12.9,
  "longitude": 77.5,
  "observation_time": "2026-12-05T08:30:00Z",
  "frp": 12.4,
  "confidence": "nominal"
}
```

**Optional extra fields (preserve, never drop):**
- `station_name`, `fetched_at`, `provider_id`, `raw`

**Confidence values accepted:** `"high"`, `"nominal"`, `"low"`, `"l"`, `"n"`, `"h"`, or numeric (MODIS 0-100, VIIRS 0-1)

---

### 2.2 Air Quality

**Module:** `app.services.openaq`

**Function names (try in order):**
- `get_air_quality`
- `fetch_air_quality`
- `get_stations`
- `fetch_latest`

**Signature:**
```python
def get_air_quality(bbox: str | tuple) -> list[dict]:
    """
    Args:
        bbox: "west,south,east,north" or (west, south, east, north)
    
    Returns:
        List of air quality records (see schema below)
    """
```

**Record schema (required fields):**
```json
{
  "source": "OpenAQ",
  "station_id": "123",
  "latitude": 12.95,
  "longitude": 77.6,
  "parameter": "pm25",
  "value": 85.0,
  "unit": "ug/m3",
  "observation_time": "2026-12-05T09:00:00Z"
}
```

**Parameter values:** `"pm25"` or `"pm10"` (case-insensitive, normalized)

**Optional extra fields:** `station_name`, `fetched_at`, `provider_id`, `raw`

---

### 2.3 Weather / Wind

**Module:** `app.services.weather`

**Function names (try in order):**
- `get_weather`
- `fetch_weather`
- `get_wind`
- `fetch_current_weather`

**Signature:**
```python
def get_weather(lat: float, lon: float) -> dict:
    """
    Args:
        lat: Latitude in degrees
        lon: Longitude in degrees
    
    Returns:
        Weather record (see schema below)
    """
```

**Record schema (required fields):**
```json
{
  "source": "Open-Meteo",
  "latitude": 12.95,
  "longitude": 77.6,
  "wind_speed_10m": 14.0,
  "wind_direction_10m": 240,
  "observation_time": "2026-12-05T09:00:00Z"
}
```

**Critical:** `wind_direction_10m` is the direction wind blows **FROM** (meteorological convention). Person 3 converts to travel direction.

**Wind speed units:** km/h (Open-Meteo default). If m/s, Person 3 converts ×3.6.

**Optional extra fields:** `fetched_at`, `provider_id`, `raw`

---

## 3. Person 2 Contracts (ML)

### 3.1 Fire Clustering

**Module:** `app.ml.fire_clustering`

**Function names (try in order):**
- `cluster_fires`
- `run_dbscan`
- `cluster_fire_detections`
- `get_clusters`

**Signature:**
```python
def cluster_fires(detections: list[dict]) -> list[dict]:
    """
    Args:
        detections: List of fire detection records (Person 1 format)
    
    Returns:
        List of cluster records (see schema below)
    """
```

**Cluster record schema (required fields):**
```json
{
  "cluster_id": "c1",
  "centroid_lat": 29.0,
  "centroid_lon": 77.0,
  "detection_count": 8,
  "total_frp": 96.5,
  "max_frp": 31.2,
  "first_observation_time": "2026-12-05T06:10:00Z",
  "last_observation_time": "2026-12-05T08:30:00Z",
  "radius_km": 3.4,
  "points": [{"latitude": 29.01, "longitude": 77.0, "frp": 12.0}]
}
```

**Accepted alternative keys (Person 3 normalizes):**
- `lat|latitude|centroid_latitude` for centroid_lat
- `lon|lng|longitude|centroid_longitude` for centroid_lon
- `label|id|cluster` for cluster_id
- `size|count|n_points` for detection_count
- `frp_sum|sum_frp` for total_frp
- `time|acq_datetime|timestamp|datetime` for observation times

**Noise clusters** (`cluster_id` = `-1`) are dropped by Person 3.

**If fields missing**, Person 3 computes from raw detections when possible.

**Return types accepted:** `list[dict]`, `dict` with list under `data|results|items|records|detections|clusters`, or `pandas.DataFrame`.

---

### 3.2 Anomaly Detection

**Module:** `app.ml.anomaly_detection`

**Function names (try in order):**
- `detect_anomalies`
- `run_isolation_forest`
- `score_air_quality`
- `get_anomalies`

**Signature:**
```python
def detect_anomalies(readings: list[dict]) -> list[dict]:
    """
    Args:
        readings: List of air quality records (Person 1 format)
    
    Returns:
        List of anomaly records (see schema below)
    """
```

**Anomaly record schema (required fields):**
```json
{
  "station_id": "123",
  "parameter": "pm25",
  "value": 185.0,
  "observation_time": "2026-12-05T09:00:00Z",
  "is_anomaly": true,
  "anomaly_score": 0.82,
  "method": "isolation_forest"
}
```

**anomaly_score:** Must be **0–1, higher = more unusual**. If sklearn `score_samples` returned (negative, lower = more unusual), Person 3 converts:
```python
score = clip((-raw_score - 0.3) / 0.4, 0, 1)
```

**is_anomaly alternatives accepted:** `anomaly`, `flag`, `outlier`, or sklearn `-1` (outlier) / `1` (inlier).

**Join key:** `(station_id, parameter)` — Person 3 joins anomalies back to readings. If no anomaly record for a reading, `is_anomaly = None` (unknown, **not** false).

**Return types accepted:** Same as clustering (list, wrapped dict, DataFrame).

---

## 4. Person 3 Output Contracts (for Person 4 Frontend)

### 4.1 Standard Envelope

**Every endpoint returns:**
```json
{
  "data": { ... },
  "meta": {
    "generated_at": "2026-12-05T09:15:00Z",
    "data_mode": "live | demo | demo_fallback",
    "sources": {
      "fire": { "status": "live", "latest_observation_time": "...", "fetched_at": "...", "age_minutes": 42, "record_count": 318, "provider": "NASA_FIRMS" },
      "air_quality": { "status": "delayed", "latest_observation_time": "...", "fetched_at": "...", "age_minutes": 190, "record_count": 57, "provider": "OpenAQ" },
      "weather": { "status": "live", "latest_observation_time": "...", "fetched_at": "...", "age_minutes": 15, "record_count": 4, "provider": "Open-Meteo" }
    },
    "integration": {
      "fire_clustering": "person2|fallback",
      "anomaly_detection": "person2|fallback",
      "fires": "person1|unavailable",
      "air_quality": "person1|unavailable",
      "weather": "person1|unavailable"
    },
    "warnings": ["human-readable strings"],
    "disclaimer": "Investigation-support only. Potential relationships are not proof of causation."
  }
}
```

**Freshness status values:** `live | delayed | cached | historical | unavailable | demo`

**Thresholds (configurable):**
- Fire: ≤3h live, ≤24h delayed, else historical
- Air quality: ≤2h live, ≤24h delayed, else historical
- Weather: ≤3h live, ≤6h delayed, else historical

---

### 4.2 Incident Object

**Returned by `/api/incidents` and `/api/incidents/{id}`:**
```json
{
  "incident_id": "inc-3f9a1c2b",
  "priority": "high",
  "priority_score": 78.5,
  "score_breakdown": [
    {"factor": "fire_cluster", "points": 16.0, "max_points": 20, "detail": "8 detections, total FRP 96.5 MW"},
    {"factor": "aq_anomaly", "points": 21.0, "max_points": 25, "detail": "PM2.5 185 µg/m³ flagged unusual (score 0.82)"},
    {"factor": "distance", "points": 18.0, "max_points": 20, "detail": "11.4 km from cluster centre to station"},
    {"factor": "wind_alignment", "points": 14.0, "max_points": 20, "detail": "Wind travels toward 160°, station bearing 155° (5° off)"},
    {"factor": "time_proximity", "points": 10.0, "max_points": 10, "detail": "AQ reading 0.5 h after latest fire detection"},
    {"factor": "data_quality", "points": 5.0, "max_points": 5, "detail": "All three sources fresh"}
  ],
  "fire_cluster_detected": true,
  "air_quality_anomaly_detected": true,
  "wind_alignment": "potentially_aligned",
  "causation_confirmed": false,
  "explanation": [
    "Nearby fire detections were clustered (8 detections)",
    "An unusual PM2.5 measurement was observed at <station>",
    "Wind direction is consistent with possible transport"
  ],
  "missing_evidence": [
    "Source of burning (agricultural/waste/forest) cannot be identified from satellite data",
    "PM2.5 anomaly may have other sources (traffic, industry, dust)",
    "Wind is model-based; terrain/mixing/precipitation not modelled"
  ],
  "recommendation": "Further verification required by the relevant authority.",
  "cluster": {
    "cluster_id": "c1",
    "centroid_lat": 29.0,
    "centroid_lon": 77.0,
    "detection_count": 8,
    "total_frp": 96.5,
    "radius_km": 3.4,
    "first_observation_time": "...",
    "last_observation_time": "..."
  },
  "station": {
    "station_id": "123",
    "station_name": "...",
    "latitude": 28.8,
    "longitude": 77.1,
    "parameter": "pm25",
    "value": 185.0,
    "unit": "ug/m3",
    "observation_time": "...",
    "is_anomaly": true,
    "anomaly_score": 0.82
  },
  "relationship": {
    "distance_km": 11.4,
    "bearing_cluster_to_station_deg": 155.0,
    "wind_from_deg": 340.0,
    "wind_toward_deg": 160.0,
    "wind_speed_kmh": 14.0,
    "angular_difference_deg": 5.0,
    "time_difference_hours": 0.5,
    "wind_source_location": "cluster_centroid"
  },
  "other_nearby_stations": [
    {"station_id": "456", "distance_km": 22.1, "is_anomaly": false}
  ],
  "geometry": {
    "link_line": {"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[77.0, 29.0], [77.1, 28.8]]}, "properties": {...}},
    "downwind_cone": {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [...]}, "properties": {...}}
  },
  "data_freshness": {
    "fire": "live",
    "air_quality": "live",
    "weather": "live"
  }
}
```

**Priority values:** `high | medium | low | minimal | insufficient_data`

**Wind alignment values:** `potentially_aligned | weakly_aligned | not_aligned | unknown`

**Coordinates:** GeoJSON uses `[longitude, latitude]` order. Plain fields use separate `latitude`/`longitude`.

**Clusters with no station within `SEARCH_RADIUS_KM` (default 75 km):**
- `priority = "insufficient_data"`
- `priority_score = null`
- `station = null`
- `missing_evidence` includes: `"Insufficient sensor coverage — no air-quality station within 75 km. Air quality is NOT assumed normal."`

---

### 4.3 Map Layers (`/api/map`)

Returns all layers in one call:
```json
{
  "layers": {
    "fire_points": { "type": "FeatureCollection", "features": [...] },
    "fire_clusters": { "type": "FeatureCollection", "features": [...] },
    "stations": { "type": "FeatureCollection", "features": [...] },
    "incident_links": { "type": "FeatureCollection", "features": [...] },
    "downwind_cones": { "type": "FeatureCollection", "features": [...] }
  }
}
```

**Feature properties** include everything needed for popups (priority, score, station name, PM value, timestamps, status) so frontend needs no extra calls.

---

### 4.4 Other Endpoints

| Endpoint | Data Returns |
|----------|--------------|
| `GET /api/health` | `{status: "ok", version, data_mode_default, uptime_seconds}` |
| `GET /api/sources/status` | `meta.sources` + `meta.integration` |
| `GET /api/fires` | `{fires: [...]}` |
| `GET /api/clusters` | `{clusters: [...]}` |
| `GET /api/stations` | `{stations: [{station_id, station_name, latitude, longitude, readings: [...], latest_pm25, latest_pm10, is_anomaly, anomaly_score}]}` |
| `GET /api/anomalies` | `{anomalies: [...person 2 schema + station coords...]}` |
| `GET /api/weather?lat=&lon=` | `{weather: {...}}` |
| `GET /api/summary` | `{totals: {...}, top_incident: ..., counts_by_priority: {...}, last_updated: ...}` |
| `POST /api/refresh` | `{refreshed: true, cleared_entries: N}` |

**Common query params:** `bbox` (west,south,east,north), `days` (1-10), `mode` (auto|live|demo), `scenario` (demo only), `refresh` (bool)

---

## 5. Critical Wind Rule (Most Common Bug)

> **Open-Meteo `wind_direction_10m` = direction wind blows FROM.**
> 
> **Smoke travels in the opposite direction: `wind_toward = (wind_from + 180) % 360`**

**Example:**
- Wind from 340° (NNW) → travels toward 160° (SSE)
- Station SSE of fire (bearing ~155°) → **aligned** (5° off)
- Station NNW of fire (bearing ~340°) → **NOT aligned** (180° off)

**Alignment classification:**
| Angular Difference | Wind Speed | Classification |
|-------------------|------------|----------------|
| ≤ 30° | ≥ 10 km/h | `potentially_aligned` |
| 30-45° | ≥ 10 km/h | `weakly_aligned` |
| 45-60° | ≥ 10 km/h | `weakly_aligned` |
| > 60° | any | `not_aligned` |
| ≤ 45° | < 2 km/h | `weakly_aligned` (stagnant) |
| any | None | `unknown` |

**Wind source priority:** Cluster centroid (cached by 0.25° grid) → Station location → Unknown

---

## 6. Priority Scoring (Explainable, 0-100)

| Factor | Max | Rule |
|--------|-----|------|
| `fire_cluster` | 20 | `10 × min(1, count/10)` + `10 × min(1, total_frp/100)` |
| `aq_anomaly` | 25 | 0 if not anomaly. Else `10` + `15 × clip((value-35)/(150-35), 0, 1)` (PM2.5) |
| `distance` | 20 | 20 if ≤10km, linear to 0 at 50km |
| `wind_alignment` | 20 | `20 × align_factor × speed_factor` |
| `time_proximity` | 10 | 10 if AQ 0-12h after fire; linear 10→3 for 12-24h; 0 if before fire or >24h |
| `data_quality` | 5 | 5 if all fresh; -2 per stale/missing source |

**Priority bands:** `high ≥ 70`, `medium 45-69.9`, `low 20-44.9`, `minimal < 20`

**Gating rules (applied after banding):**
1. No station within radius → `insufficient_data`, score `null`
2. No confirmed anomaly → cap at `low`
3. `high` requires: anomaly=True, distance ≤50km, alignment ∈ {potentially/weakly aligned}, time score > 0
4. Wind unknown → cap at `medium`
5. `causation_confirmed` always `false`

**Language rules:** Use "Potential relationship identified", "Wind conditions are consistent with possible transport", "Unusual air-quality observation", "Investigation priority", "Further verification required". **Never** use banned phrases (see `ml/risk_engine.py`).

---

## 7. Data Modes

| Mode | Behavior |
|------|----------|
| `live` | Use Person 1/2 only; failures → warnings + empty layers |
| `demo` | Use built-in synthetic scenarios only |
| `auto` (default) | Try live; if no usable fires **or** no usable stations **or** exception → fallback to demo with `data_mode: "demo_fallback"` and warning |

**Demo scenarios:** `aligned` (default), `opposite_wind`, `no_coverage`

All demo data has `"source": "DEMO_SYNTHETIC"` and is clearly labelled.

---

## 8. Error Handling

- **Never HTTP 500 for upstream failures** — return 200 with partial results + `warnings`
- **Validation errors** → 422 with envelope
- **True bugs** → 500 with envelope containing `"internal error: ..."`
- **Missing data** → not zero, not "normal" — surface in `warnings` and `missing_evidence`

---

## 9. Testing Person 1/2 Integration

Person 3's `registry.py` uses `importlib` to find functions. To test integration:

```python
# In your module, export one of the candidate names:
# app/services/firms.py
def get_fire_detections(bbox, days):
    return [...]  # List of dicts per schema

# app/ml/fire_clustering.py
def cluster_fires(detections):
    return [...]  # List of cluster dicts per schema
```

Person 3 will log which functions were found on startup:
```
fires: person1:app.services.firms.get_fire_detections
fire_clustering: person2:app.ml.fire_clustering.cluster_fires
...
```

---

## 10. Deployment

**Render.yaml** included in backend root. Requires:
- `SMOKETRACE_DATA_MODE=auto`
- `NASA_FIRMS_MAP_KEY` (sync: false)
- `OPENAQ_API_KEY` (sync: false)

**Health check:** `GET /api/health` (must return 200 in <100ms)

---

## 11. Quick Verification Checklist

Run these to verify integration:

```bash
# 1. Start backend (no Person 1/2 modules needed)
uvicorn app.main:app --reload

# 2. Health check
curl http://localhost:8000/api/health

# 3. Demo aligned scenario → high incident
curl "http://localhost:8000/api/incidents?mode=demo&scenario=aligned"

# 4. Demo opposite wind → no high, not_aligned
curl "http://localhost:8000/api/incidents?mode=demo&scenario=opposite_wind"

# 5. Demo no coverage → insufficient_data
curl "http://localhost:8000/api/incidents?mode=demo&scenario=no_coverage"

# 6. Map layers
curl "http://localhost:8000/api/map?mode=demo"

# 7. Run tests
pytest -q
```

All tests should pass. If Person 1/2 modules are added later, restart and check logs show `person1`/`person2` in `meta.integration`.
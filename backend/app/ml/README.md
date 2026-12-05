# SmokeTrace AI Intelligence Engine

This module contains the ML intelligence engine for SmokeTrace AI, providing geospatial clustering and anomaly detection for environmental data.

## Features

- **Fire Hotspot Clustering:** Groups nearby NASA FIRMS fire detections using DBSCAN (spherical Haversine distance).
- **Air-Quality Anomaly Detection:** Identifies unusual PM2.5/PM10 readings using Isolation Forest, with baseline and time-feature engineering.
- **ML Pipeline:** Unified interface to run both fire and air-quality intelligence.
- **Model Persistence:** Supports training, saving, and loading fitted models.

## Usage

### Prerequisites
- Python 3.11+
- Installed dependencies: `pandas`, `numpy`, `scikit-learn`, `geopandas`, `shapely`, `joblib`

### Running the Pipeline

```python
from backend.app.ml.ml_pipeline import run_ml_pipeline

# Example:
result = run_ml_pipeline(
    fire_data=list_of_fire_records,
    historical_aq_data=list_of_historical_aq_records,
    current_aq_data=list_of_current_aq_records
)
```

### Running Tests

```bash
pytest tests/
```

### Running the End-to-End Audit

A hermetic audit script exercises every module, including the stale-model /
fresh-data precedence path, multi-station baselines, PM2.5/PM10 separation,
JSON serialisation and edge cases. It writes no artifacts to the repo.

```bash
python audit_ml_engine.py
```

## Integration Notes for Person 3

`run_ml_pipeline(...)` returns a plain `dict` that is fully JSON-serialisable:

```python
{
  "status": "success" | "warning",
  "timestamp": "<ISO-8601 UTC>",
  "fire_clustering": {
      "clusters": [ {cluster_id, detection_count, centroid_latitude,
                     centroid_longitude, average_frp, maximum_frp,
                     first_observation_time, last_observation_time} ],
      "detections": [ <original record + cluster_id> ],
      "summary": {...}
  },
  "air_quality_anomalies": {
      "anomalies": [ {station_id, latitude, longitude, parameter,
                      measured_value, unit, anomaly_label (-1|1),
                      anomaly_score, observation_time, status,
                      explanation, execution_mode} ],
      "summary": {...}
  },
  "data_quality_notes": [ ... ]
}
```

Person 3 consumes only the cluster centroids/timestamps and the anomaly
station coordinates/timestamps. Distance, wind-alignment and priority scoring
remain Person 3's responsibility.

### Execution modes (scientific honesty)

- `on_the_fly_model` — Isolation Forest trained from the fresh historical data
  supplied in the request. Fresh data always takes precedence over a saved
  model so results reflect the current baseline.
- `fitted_model` — a previously trained model loaded from `model_dir`
  (used only when no fresh historical data is available).
- `fallback_heuristic` — station z-score / guideline thresholds when there is
  not enough data to fit a model (`insufficient_data` is reported where no
  station baseline exists).
- DBSCAN is an unsupervised clustering step, not a supervised predictor.

## Implementation Modules

- `fire_clustering.py`: DBSCAN clustering.
- `aq_anomaly_detection.py`: Isolation Forest anomaly detection.
- `feature_engineering.py`: Data preprocessing features.
- `model_training.py` & `model_loader.py`: ML model lifecycle.
- `ml_pipeline.py`: Unified API integration.

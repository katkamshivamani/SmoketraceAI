"""Comprehensive, hermetic end-to-end audit of the SmokeTrace AI ML engine.

Uses an isolated temporary model directory so no artifacts are written to the repo.
Run with:  python audit_ml_engine.py
"""

import json
import random
import tempfile
import os

from backend.app.ml import (
    detect_fire_clusters,
    detect_air_quality_anomalies,
    run_ml_pipeline,
    train_isolation_forest,
    load_trained_model,
    validate_fire_data,
    validate_and_clean_aq_data,
)

random.seed(42)
PASS, FAIL = [], []


def check(name, condition, detail=""):
    if condition:
        PASS.append(name)
        print(f"  [PASS] {name} {detail}")
    else:
        FAIL.append(name)
        print(f"  [FAIL] {name} {detail}")


def make_history(days=30, station="s1", param="pm25", base=30.0):
    rows = []
    for day in range(1, days + 1):
        for hour in range(8, 20):
            diurnal = 5 * ((hour - 14) / 6) ** 2
            val = max(5.0, base + random.uniform(-5, 8) + diurnal)
            rows.append({
                "station_id": station, "parameter": param, "value": val,
                "unit": "ug/m3",
                "observation_time": f"2026-11-{((day - 1) % 28) + 1:02d}T{hour}:00:00Z",
                "latitude": 12.9, "longitude": 77.5,
            })
    return rows


print("=" * 72)
print("SMOKETRACE AI  -  FINAL ML ENGINE AUDIT")
print("=" * 72)

# ---------------------------------------------------------------
# 1. FIRE CLUSTERING
# ---------------------------------------------------------------
print("\n[1] FIRE HOTSPOT CLUSTERING (DBSCAN + Haversine)")
fire_data = []
for i in range(5):  # Cluster A ~ Whitefield
    fire_data.append({"latitude": 12.9698 + random.uniform(-0.001, 0.001),
                      "longitude": 77.7499 + random.uniform(-0.001, 0.001),
                      "frp": random.uniform(10, 40),
                      "observation_time": f"2026-12-05T{10+i}:00:00Z",
                      "confidence": "nominal", "source": "NASA_FIRMS"})
for i in range(4):  # Cluster B ~ Peenya
    fire_data.append({"latitude": 13.0280 + random.uniform(-0.001, 0.001),
                      "longitude": 77.5200 + random.uniform(-0.001, 0.001),
                      "frp": random.uniform(15, 50),
                      "observation_time": f"2026-12-05T{11+i}:00:00Z",
                      "confidence": "nominal", "source": "NASA_FIRMS"})
# 2 isolated noise points
fire_data.append({"latitude": 13.0827, "longitude": 80.2707, "frp": 55.0, "observation_time": "2026-12-05T12:00:00Z"})
fire_data.append({"latitude": 12.9716, "longitude": 77.5946, "frp": 12.0, "observation_time": "2026-12-05T13:00:00Z"})

fc = detect_fire_clusters(fire_data, eps_km=2.0, min_samples=3)
check("2 hotspot clusters found", fc["summary"]["cluster_count"] == 2, f"got {fc['summary']['cluster_count']}")
check("noise points retained", fc["summary"]["noise_detections"] == 2, f"got {fc['summary']['noise_detections']}")
check("all detections preserved", len(fc["detections"]) == len(fire_data))
check("cluster stats complete",
      all(k in fc["clusters"][0] for k in
          ["cluster_id", "detection_count", "centroid_latitude", "centroid_longitude",
           "average_frp", "maximum_frp", "first_observation_time", "last_observation_time"]))
check("fire output JSON-serialisable", bool(json.dumps(fc)))

# ---------------------------------------------------------------
# 2. ANOMALY DETECTION - fresh data & stale-model precedence
# ---------------------------------------------------------------
print("\n[2] AIR-QUALITY ANOMALY DETECTION (Isolation Forest)")
historical = make_history(days=30, station="s1", param="pm25", base=30.0)
current = [
    {"station_id": "s1", "parameter": "pm25", "value": 32.5, "unit": "ug/m3",
     "observation_time": "2026-12-05T10:00:00Z", "latitude": 12.9, "longitude": 77.5},
    {"station_id": "s1", "parameter": "pm25", "value": 180.0, "unit": "ug/m3",
     "observation_time": "2026-12-05T11:00:00Z", "latitude": 12.9, "longitude": 77.5},
]
aq = detect_air_quality_anomalies(historical_data=historical, current_data=current)
labels = {a["measured_value"]: a["anomaly_label"] for a in aq["anomalies"]}
check("normal reading labelled normal", labels.get(32.5) == 1, f"got {labels.get(32.5)}")
check("180 spike labelled anomaly", labels.get(180.0) == -1, f"got {labels.get(180.0)}")
check("anomaly explanation present", all(a["explanation"] for a in aq["anomalies"]))
check("AQ output JSON-serialisable", bool(json.dumps(aq)))

# Stale-model precedence test: train on tiny old data, then run with fresh data
with tempfile.TemporaryDirectory() as tmp:
    old = make_history(days=2, station="s1", param="pm25", base=20.0)
    tr = train_isolation_forest(old, parameter="pm25", model_dir=tmp)
    check("model training succeeds", tr["status"] == "success", tr.get("reason", ""))
    loaded = load_trained_model("pm25", model_dir=tmp)
    check("trained model loads", loaded is not None)

    # Fresh historical data (very different baseline) must take precedence
    fresh = make_history(days=30, station="s1", param="pm25", base=30.0)
    aq2 = detect_air_quality_anomalies(
        historical_data=fresh, current_data=current, model_dir=tmp
    )
    modes = aq2["summary"]["execution_modes"]
    check("fresh data overrides stale model", modes == ["on_the_fly_model"], f"got {modes}")
    labels2 = {a["measured_value"]: a["anomaly_label"] for a in aq2["anomalies"]}
    check("spike still flagged with fresh data", labels2.get(180.0) == -1, f"got {labels2.get(180.0)}")

# ---------------------------------------------------------------
# 3. MULTI-STATION BASELINES
# ---------------------------------------------------------------
print("\n[3] MULTI-STATION BASELINE SEPARATION")
hist_multi = make_history(days=10, station="s1", param="pm25", base=20.0) + \
             make_history(days=10, station="s2", param="pm25", base=80.0)
cur_multi = [
    {"station_id": "s1", "parameter": "pm25", "value": 80.0, "unit": "ug/m3",
     "observation_time": "2026-12-05T10:00:00Z", "latitude": 12.9, "longitude": 77.5},
    {"station_id": "s2", "parameter": "pm25", "value": 82.0, "unit": "ug/m3",
     "observation_time": "2026-12-05T10:00:00Z", "latitude": 13.0, "longitude": 77.6},
]
aq3 = detect_air_quality_anomalies(historical_data=hist_multi, current_data=cur_multi)
res = {a["station_id"]: a["status"] for a in aq3["anomalies"]}
check("s1 high-vs-own-baseline is anomaly", res.get("s1") == "anomaly", f"got {res.get('s1')}")
check("s2 value normal-vs-own-baseline", res.get("s2") == "normal", f"got {res.get('s2')}")

# ---------------------------------------------------------------
# 4. PM2.5 / PM10 SEPARATION
# ---------------------------------------------------------------
print("\n[4] PM2.5 vs PM10 SEPARATION")
hist_pm = make_history(days=10, station="s1", param="pm25", base=30.0) + \
          make_history(days=10, station="s1", param="pm10", base=60.0)
cur_pm = [
    {"station_id": "s1", "parameter": "pm25", "value": 35.0, "unit": "ug/m3",
     "observation_time": "2026-12-05T10:00:00Z", "latitude": 12.9, "longitude": 77.5},
    {"station_id": "s1", "parameter": "pm10", "value": 65.0, "unit": "ug/m3",
     "observation_time": "2026-12-05T10:00:00Z", "latitude": 12.9, "longitude": 77.5},
]
aq4 = detect_air_quality_anomalies(historical_data=hist_pm, current_data=cur_pm)
params = sorted(a["parameter"] for a in aq4["anomalies"])
check("both pollutants evaluated separately", params == ["pm10", "pm25"], f"got {params}")

# ---------------------------------------------------------------
# 5. FULL PIPELINE
# ---------------------------------------------------------------
print("\n[5] UNIFIED ML PIPELINE")
with tempfile.TemporaryDirectory() as tmp:
    pipe = run_ml_pipeline(fire_data=fire_data, historical_aq_data=historical,
                           current_aq_data=current, eps_km=2.0, min_samples=3, model_dir=tmp)
    check("pipeline status success", pipe["status"] == "success", pipe["status"])
    check("pipeline fire clusters", len(pipe["fire_clustering"]["clusters"]) == 2)
    check("pipeline AQ anomalies", pipe["air_quality_anomalies"]["summary"]["anomaly_count"] == 1)
    blob = json.dumps(pipe)
    check("pipeline fully JSON-serialisable", bool(json.loads(blob)), f"{len(blob)} bytes")
    check("timestamp present", "timestamp" in pipe)

# ---------------------------------------------------------------
# 6. EDGE CASES
# ---------------------------------------------------------------
print("\n[6] EDGE CASES / GRACEFUL HANDLING")
check("empty fire -> 0 clusters", detect_fire_clusters([])["summary"]["cluster_count"] == 0)
check("empty AQ -> 0 evaluated", detect_air_quality_anomalies([], [])["summary"]["total_evaluated"] == 0)
check("single fire -> noise only", detect_fire_clusters(
    [{"latitude": 12.0, "longitude": 77.0, "frp": 10}])["summary"]["noise_detections"] == 1)
check("invalid coords dropped", len(validate_fire_data(
    [{"latitude": 999, "longitude": 77.0}, {"latitude": 12.0, "longitude": 77.0}])) == 1)
check("negative AQ values dropped", len(validate_and_clean_aq_data(
    [{"station_id": "s", "parameter": "pm25", "value": -3, "observation_time": "2026-12-05T10:00:00Z"},
     {"station_id": "s", "parameter": "pm25", "value": 20, "observation_time": "2026-12-05T10:00:00Z"}])) == 1)
none_pipe = run_ml_pipeline(None, None, None)
check("None inputs handled", none_pipe["status"] == "warning", none_pipe["status"])
with tempfile.TemporaryDirectory() as tmp:
    check("missing model -> None (no crash)", load_trained_model("pm25", model_dir=tmp) is None)

# ---------------------------------------------------------------
print("\n" + "=" * 72)
print(f"RESULT: {len(PASS)} passed, {len(FAIL)} failed")
if FAIL:
    print("FAILED CHECKS:", FAIL)
print("=" * 72)

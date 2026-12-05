"""
Module B: Air-Quality Anomaly Detection using Isolation Forest.

Identifies unusual PM2.5 and PM10 measurements relative to historical air-quality patterns.
Uses Scikit-learn's Isolation Forest with feature engineering (station baselines, time features)
and provides fallback heuristic detection when historical data is insufficient.
"""

import logging
from typing import Any, Dict, List, Optional, Union
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

from backend.app.ml.feature_engineering import (
    validate_and_clean_aq_data,
    calculate_station_baselines,
    prepare_feature_matrix,
)
from backend.app.ml.model_loader import load_trained_model

logger = logging.getLogger(__name__)

# Minimum number of historical samples required to fit a meaningful Isolation Forest.
# Below this threshold, the module falls back to a saved model or heuristic logic.
MIN_HISTORICAL_SAMPLES = 5


def _build_explanation(
    val: float,
    param: str,
    baseline_mean: Optional[float],
    anomaly_label: int,
    anomaly_score: float,
    mode: str
) -> str:
    """Generate human-readable scientific explanation for anomaly detection outcome."""
    param_label = param.upper()
    if anomaly_label == -1:
        if baseline_mean is not None and baseline_mean > 0:
            ratio = val / baseline_mean
            return (
                f"Unusual {param_label} reading ({val} ug/m3) is {ratio:.1f}x the station baseline mean ({baseline_mean:.1f} ug/m3). "
                f"Flagged as anomaly (score: {anomaly_score:.3f}, mode: {mode}). Note: anomaly indicates unusual pattern, not verified source."
            )
        else:
            return (
                f"Unusual {param_label} reading ({val} ug/m3) significantly exceeds normal threshold. "
                f"Flagged as anomaly (score: {anomaly_score:.3f}, mode: {mode})."
            )
    elif anomaly_label == 1:
        if baseline_mean is not None:
            return (
                f"{param_label} reading ({val} ug/m3) is within expected historical bounds for this station "
                f"(baseline mean: {baseline_mean:.1f} ug/m3, score: {anomaly_score:.3f})."
            )
        else:
            return f"{param_label} reading ({val} ug/m3) is within standard physiological ranges (score: {anomaly_score:.3f})."
    else:  # label == 0 (insufficient data fallback)
        return (
            f"Insufficient historical data to reliably train ML model for {param_label} at this station. "
            f"Evaluated via threshold heuristic."
        )


def detect_air_quality_anomalies(
    historical_data: Optional[Union[List[Dict[str, Any]], pd.DataFrame]] = None,
    current_data: Optional[Union[List[Dict[str, Any]], pd.DataFrame]] = None,
    model: Optional[Dict[str, Any]] = None,
    contamination: float = 0.3,
    n_estimators: int = 100,
    random_state: int = 42,
    model_dir: str = "models"
) -> Dict[str, Any]:
    """
    Detect air quality anomalies (PM2.5 / PM10) using Isolation Forest or dynamic station baselines.

    Parameters
    ----------
    historical_data : list of dicts or pd.DataFrame, optional
        Historical air quality records used for baseline calculation / model fitting if model is not provided.
    current_data : list of dicts or pd.DataFrame, optional
        Current air quality measurements to be evaluated for anomalies.
        If current_data is None/empty, historical_data itself is evaluated.
    model : dict, optional
        Pre-loaded model bundle dict from model_loader. Contains 'model', 'scaler', 'baselines', etc.
    contamination : float, default 0.3
        Contamination factor for Isolation Forest fitting when model is trained on the fly.
    n_estimators : int, default 100
        Number of trees in Isolation Forest ensemble.
    random_state : int, default 42
        Random seed for reproducibility.
    model_dir : str, default "models"
        Directory to search for saved models when no fresh historical data is available.

    Returns
    -------
    dict
        - "anomalies": List of evaluated measurement dicts with anomaly_label, anomaly_score, status, explanation.
        - "summary": Summary stats (total_evaluated, anomaly_count, normal_count, execution_mode).
    """
    # Step 1: Handle data inputs
    eval_raw = current_data if current_data is not None else historical_data
    if eval_raw is None:
        eval_raw = []

    eval_df = validate_and_clean_aq_data(eval_raw)
    hist_df = validate_and_clean_aq_data(historical_data) if historical_data is not None else pd.DataFrame()

    if eval_df.empty:
        logger.info("Empty evaluation dataset provided to detect_air_quality_anomalies.")
        return {
            "anomalies": [],
            "summary": {
                "total_evaluated": 0,
                "anomaly_count": 0,
                "normal_count": 0,
                "execution_mode": "empty"
            }
        }

    # Prepare combined historical baseline pool if hist_df is available
    baseline_source_df = hist_df if not hist_df.empty else eval_df
    baselines = calculate_station_baselines(baseline_source_df)

    results = []

    # Process separately by parameter (PM2.5 and PM10)
    grouped_params = eval_df.groupby("parameter")

    for param, p_df in grouped_params:
        param_str = str(param)
        param_hist_count = len(baseline_source_df[baseline_source_df["parameter"] == param_str]) if not baseline_source_df.empty else 0

        # Decide execution strategy. Fresh historical data should take precedence
        # over a potentially stale saved model, so that anomaly detection always
        # reflects the most current available baseline context.
        if param_hist_count >= MIN_HISTORICAL_SAMPLES:
            # Mode B: Train on-the-fly using fresh historical/current data
            mode = "on_the_fly_model"
            param_hist = baseline_source_df[baseline_source_df["parameter"] == param_str]
            param_base = calculate_station_baselines(param_hist)

            # Check if we have multiple stations with sufficient data
            station_counts = param_hist.groupby("station_id").size()
            multi_station = (station_counts >= 5).sum() > 1

            if multi_station:
                # Train per-station models
                station_models = {}
                station_scalers = {}
                for st_id, st_hist in param_hist.groupby("station_id"):
                    if len(st_hist) >= 5:
                        st_base = calculate_station_baselines(st_hist)
                        X_st, _ = prepare_feature_matrix(st_hist, baselines=st_base)
                        scaler_st = StandardScaler()
                        X_st_s = scaler_st.fit_transform(X_st)
                        iso_st = IsolationForest(
                            contamination=contamination,
                            n_estimators=n_estimators,
                            random_state=random_state
                        )
                        iso_st.fit(X_st_s)
                        station_models[st_id] = iso_st
                        station_scalers[st_id] = scaler_st

                # Evaluate each current point with its station's model
                preds = []
                raw_scores = []
                for _, row in p_df.iterrows():
                    st_id = str(row.get("station_id", "unknown_station"))
                    if st_id in station_models:
                        # Use station-specific model AND station-specific baselines
                        st_hist = param_hist[param_hist["station_id"] == st_id]
                        st_base = calculate_station_baselines(st_hist)
                        X_eval_st, _ = prepare_feature_matrix(pd.DataFrame([row]), baselines=st_base)
                        X_eval_st_s = station_scalers[st_id].transform(X_eval_st)
                        pred = station_models[st_id].predict(X_eval_st_s)[0]
                        score = station_models[st_id].decision_function(X_eval_st_s)[0]
                        preds.append(int(pred))
                        raw_scores.append(float(score))
                    else:
                        # Fallback for unknown station
                        preds.append(1)
                        raw_scores.append(0.0)
            else:
                # Single station or mixed - train global model
                X_train, _ = prepare_feature_matrix(param_hist, baselines=param_base)
                iso_model = IsolationForest(
                    contamination=contamination,
                    n_estimators=n_estimators,
                    random_state=random_state
                )
                iso_model.fit(X_train)

                X_eval, _ = prepare_feature_matrix(p_df, baselines=param_base)
                raw_scores = iso_model.decision_function(X_eval)
                preds = iso_model.predict(X_eval)

            model_baselines = param_base

        else:
            # No fresh historical data - try loaded saved model, else fallback
            param_model_bundle = model
            if param_model_bundle is None or param_model_bundle.get("parameter") != param_str:
                param_model_bundle = load_trained_model(param_str, model_dir=model_dir)

            if param_model_bundle is not None:
                # Mode A: Pre-loaded / saved model
                mode = "fitted_model"
                iso_model = param_model_bundle["model"]
                scaler = param_model_bundle.get("scaler")
                model_baselines = param_model_bundle.get("baselines", baselines)

                X, _ = prepare_feature_matrix(p_df, baselines=model_baselines)
                if scaler is not None:
                    X_scaled = scaler.transform(X)
                else:
                    X_scaled = X

                raw_scores = iso_model.decision_function(X_scaled)  # higher = normal, lower = anomaly
                preds = iso_model.predict(X_scaled)  # 1 = normal, -1 = anomaly

            else:
                # Mode C: Fallback heuristic mode (insufficient historical data for ML)
                mode = "fallback_heuristic"
                raw_scores = []
                preds = []
                model_baselines = baselines

                for _, row in p_df.iterrows():
                    st_id = str(row.get("station_id", "unknown_station"))
                    val = float(row.get("value", 0.0))
                    b = model_baselines.get((st_id, param_str))

                    if b is not None and b["count"] >= 2:
                        # Station Z-score threshold
                        z = (val - b["mean"]) / b["std"]
                        if z > 2.5 or val > max(b["q75"] * 1.8, 50.0):
                            preds.append(-1)
                            raw_scores.append(float(-min(z / 5.0, 1.0)))
                        else:
                            preds.append(1)
                            raw_scores.append(float(max(1.0 - z / 5.0, 0.1)))
                    else:
                        # General safety threshold fallback (e.g. WHO 24h guidelines: PM2.5 > 35 ug/m3, PM10 > 45 ug/m3)
                        threshold = 35.0 if param_str == "pm25" else 45.0
                        if val > threshold:
                            preds.append(-1)
                            raw_scores.append(-0.5)
                        else:
                            preds.append(1)
                            raw_scores.append(0.5)

        # Format output records
        for idx, (_, row) in enumerate(p_df.iterrows()):
            pred_label = int(preds[idx])
            score_val = float(raw_scores[idx])
            st_id = str(row.get("station_id", "unknown_station"))
            val = float(row.get("value", 0.0))
            unit = str(row.get("unit", "ug/m3"))
            obs_time = row["observation_time"].isoformat() if pd.notna(row.get("observation_time")) else None

            b_info = model_baselines.get((st_id, param_str)) if model_baselines else None
            b_mean = b_info["mean"] if b_info else None

            if mode == "fallback_heuristic" and b_info is None:
                status_str = "insufficient_data" if pred_label == 1 else "anomaly"
            else:
                status_str = "anomaly" if pred_label == -1 else "normal"

            explanation = _build_explanation(
                val=val,
                param=param_str,
                baseline_mean=b_mean,
                anomaly_label=pred_label,
                anomaly_score=score_val,
                mode=mode
            )

            results.append({
                "station_id": st_id,
                "latitude": float(row["latitude"]) if pd.notna(row.get("latitude")) else None,
                "longitude": float(row["longitude"]) if pd.notna(row.get("longitude")) else None,
                "parameter": param_str,
                "measured_value": val,
                "unit": unit,
                "anomaly_label": pred_label,  # -1 = anomaly, 1 = normal
                "anomaly_score": round(score_val, 4),
                "observation_time": obs_time,
                "status": status_str,
                "explanation": explanation,
                "execution_mode": mode
            })

    anomaly_count = sum(1 for r in results if r["anomaly_label"] == -1)
    normal_count = sum(1 for r in results if r["anomaly_label"] == 1)
    modes_used = list(set(r["execution_mode"] for r in results))

    return {
        "anomalies": results,
        "summary": {
            "total_evaluated": len(results),
            "anomaly_count": anomaly_count,
            "normal_count": normal_count,
            "execution_modes": modes_used
        }
    }

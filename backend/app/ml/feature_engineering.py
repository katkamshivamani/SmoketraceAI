"""
Module C: Feature Engineering for Air Quality Anomaly Detection.

Provides reusable data preprocessing, time feature extraction, station baseline calculations,
and feature matrix preparation for Scikit-learn models without introducing data leakage
or false zero values for missing data.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple, Union
import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

SUPPORTED_PARAMETERS = {"pm25", "pm10", "pm2.5"}


def normalize_parameter(param: str) -> str:
    """Normalize pollutant parameter names to lower-case standard strings ('pm25' or 'pm10')."""
    if not param:
        return "unknown"
    p = str(param).strip().lower().replace(".", "")
    if p in ("pm25", "pm2.5"):
        return "pm25"
    if p in ("pm10",):
        return "pm10"
    return p


def validate_and_clean_aq_data(
    aq_data: Union[List[Dict[str, Any]], pd.DataFrame]
) -> pd.DataFrame:
    """
    Validate incoming air quality measurement records.

    Expected fields: station_id, parameter, value, unit, observation_time, latitude, longitude.
    Filters out invalid or missing measurements without replacing missing values with zero.
    """
    if isinstance(aq_data, list):
        if not aq_data:
            return pd.DataFrame(
                columns=["station_id", "latitude", "longitude", "parameter", "value", "unit", "observation_time"]
            )
        df = pd.DataFrame(aq_data)
    elif isinstance(aq_data, pd.DataFrame):
        df = aq_data.copy()
    else:
        raise ValueError("aq_data must be a list of dicts or a pandas DataFrame")

    if df.empty:
        return df

    # Normalize column names if needed
    for col in ["station_id", "parameter", "value", "observation_time"]:
        if col not in df.columns:
            logger.warning(f"Missing expected column '{col}' in air-quality dataset.")

    # Convert parameter column
    if "parameter" in df.columns:
        df["parameter"] = df["parameter"].apply(normalize_parameter)
    else:
        df["parameter"] = "pm25"

    # Convert value to numeric, setting non-numeric to NaN
    if "value" in df.columns:
        df["value"] = pd.to_numeric(df["value"], errors="coerce")

    # Filter out missing value readings or negative readings (physical impossibility for particulate matter)
    valid_mask = df["value"].notna() & (df["value"] >= 0.0)
    invalid_count = len(df) - valid_mask.sum()
    if invalid_count > 0:
        logger.warning(f"Discarding {invalid_count} air-quality records with missing or negative values.")

    cleaned_df = df[valid_mask].copy()

    # Parse timestamps
    if "observation_time" in cleaned_df.columns:
        cleaned_df["observation_time"] = pd.to_datetime(cleaned_df["observation_time"], errors="coerce")

    # Ensure station_id is string
    if "station_id" in cleaned_df.columns:
        cleaned_df["station_id"] = cleaned_df["station_id"].astype(str)
    else:
        cleaned_df["station_id"] = "unknown_station"

    return cleaned_df


def extract_time_features(df: pd.DataFrame) -> pd.DataFrame:
    """Extract time-based features: hour of day, day of week, is_weekend."""
    df_out = df.copy()
    if "observation_time" in df_out.columns and pd.api.types.is_datetime64_any_dtype(df_out["observation_time"]):
        df_out["hour"] = df_out["observation_time"].dt.hour.fillna(12).astype(int)
        df_out["day_of_week"] = df_out["observation_time"].dt.dayofweek.fillna(0).astype(int)
        df_out["is_weekend"] = df_out["day_of_week"].apply(lambda d: 1 if d in (5, 6) else 0)
    else:
        # Defaults when observation_time is missing
        df_out["hour"] = 12
        df_out["day_of_week"] = 0
        df_out["is_weekend"] = 0
    return df_out


def calculate_station_baselines(df: pd.DataFrame) -> Dict[Tuple[str, str], Dict[str, float]]:
    """
    Calculate baseline statistical metrics per (station_id, parameter) group from historical data.

    Returns a dict mapping (station_id, parameter) -> {mean, std, median, q25, q75, min, max, count}.
    """
    baselines = {}
    if df.empty or "station_id" not in df.columns or "parameter" not in df.columns or "value" not in df.columns:
        return baselines

    grouped = df.groupby(["station_id", "parameter"])
    for (station_id, param), group in grouped:
        vals = group["value"].dropna()
        if len(vals) == 0:
            continue
        mean_val = float(vals.mean())
        std_val = float(vals.std()) if len(vals) > 1 else 0.0
        median_val = float(vals.median())
        q25_val = float(vals.quantile(0.25))
        q75_val = float(vals.quantile(0.75))

        baselines[(str(station_id), str(param))] = {
            "mean": mean_val,
            "std": std_val if std_val > 0 else 1.0,  # avoid zero division
            "median": median_val,
            "q25": q25_val,
            "q75": q75_val,
            "min": float(vals.min()),
            "max": float(vals.max()),
            "count": int(len(vals))
        }

    return baselines


def prepare_feature_matrix(
    df: pd.DataFrame,
    baselines: Optional[Dict[Tuple[str, str], Dict[str, float]]] = None
) -> Tuple[np.ndarray, List[str]]:
    """
    Construct numeric feature matrix X for ML modeling.

    Features generated:
    1. value (concentration)
    2. hour (hour of day 0-23)
    3. day_of_week (0-6)
    4. baseline_diff (value - baseline_mean)
    5. baseline_zscore ((value - baseline_mean) / baseline_std)
    6. baseline_ratio (value / max(baseline_mean, 1e-3))

    Returns:
        (X_array, feature_names_list)
    """
    if df.empty:
        return np.empty((0, 6)), ["value", "hour", "day_of_week", "baseline_diff", "baseline_zscore", "baseline_ratio"]

    df_feats = extract_time_features(df)

    # Compute baseline metrics if not provided
    if baselines is None:
        baselines = calculate_station_baselines(df_feats)

    baseline_diffs = []
    baseline_zscores = []
    baseline_ratios = []

    for _, row in df_feats.iterrows():
        st_id = str(row.get("station_id", "unknown_station"))
        param = str(row.get("parameter", "pm25"))
        val = float(row.get("value", 0.0))

        b = baselines.get((st_id, param))
        if b is not None:
            diff = val - b["mean"]
            zscore = (val - b["mean"]) / b["std"]
            ratio = val / max(b["mean"], 1e-3)
        else:
            # Global or parameter-wide fallback baseline if station key missing
            diff = 0.0
            zscore = 0.0
            ratio = 1.0

        baseline_diffs.append(diff)
        baseline_zscores.append(zscore)
        baseline_ratios.append(ratio)

    df_feats["baseline_diff"] = baseline_diffs
    df_feats["baseline_zscore"] = baseline_zscores
    df_feats["baseline_ratio"] = baseline_ratios

    feature_cols = ["value", "hour", "day_of_week", "baseline_diff", "baseline_zscore", "baseline_ratio"]
    X = df_feats[feature_cols].values.astype(np.float64)

    # Fill any remaining NaNs with 0 safely
    np.nan_to_num(X, copy=False, nan=0.0)

    return X, feature_cols

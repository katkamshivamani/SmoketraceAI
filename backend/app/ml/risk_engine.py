"""Explainable priority scoring engine for SmokeTrace.

Transparent weighted rule-based score (0-100) with full breakdown.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.schemas import (
    FireCluster, AirQualityRecord, WindAlignment, PriorityLevel,
    ScoreBreakdownItem, Incident
)
from app.config import get_settings
from app.core.geo import angular_difference_deg, wind_toward_deg


@dataclass(frozen=True)
class ScoringConfig:
    """Configuration for priority scoring (no magic numbers in logic)."""
    # Distance scoring
    full_score_distance_km: float = field(default_factory=lambda: get_settings().full_score_distance_km)
    zero_score_distance_km: float = field(default_factory=lambda: get_settings().zero_score_distance_km)
    
    # Fire cluster factor (max 20)
    fire_cluster_max: float = 20.0
    fire_count_ref: float = 10.0  # detections for full count points
    fire_frp_ref: float = 100.0   # total FRP for full FRP points
    
    # AQ anomaly factor (max 25)
    aq_anomaly_max: float = 25.0
    aq_base_points: float = 10.0  # points for being flagged
    aq_value_ref_low: float = 35.0   # PM2.5 reference low (µg/m³)
    aq_value_ref_high: float = 150.0 # PM2.5 reference high
    aq_pm10_ref_low: float = 60.0
    aq_pm10_ref_high: float = 250.0
    
    # Distance factor (max 20)
    distance_max: float = 20.0
    
    # Wind alignment factor (max 20)
    wind_max: float = 20.0
    # Alignment factors by angle
    align_factor_excellent: float = 1.0    # ≤20°
    align_factor_good: float = 0.85        # ≤30°
    align_factor_fair: float = 0.5         # ≤45°
    align_factor_weak: float = 0.3         # ≤60°
    align_factor_none: float = 0.0         # >60°
    # Speed factors
    speed_factor_stagnant: float = 0.3     # <2 km/h
    speed_factor_low: float = 0.7          # <10 km/h
    speed_factor_normal: float = 1.0       # ≥10 km/h
    
    # Time proximity factor (max 10)
    time_max: float = 10.0
    time_recent_hours: float = 12.0        # full points
    time_delayed_hours: float = 24.0       # linear decay to 3
    time_delayed_min_points: float = 3.0
    
    # Data quality factor (max 5)
    data_quality_max: float = 5.0
    data_quality_penalty: float = 2.0      # per stale/missing source
    
    # Priority bands
    high_threshold: float = 70.0
    medium_threshold: float = 45.0
    low_threshold: float = 20.0
    
    # Gating rules
    high_requires_anomaly: bool = True
    high_requires_distance_within_zero: bool = True
    high_requires_alignment: bool = True
    high_requires_time_score_positive: bool = True
    unknown_wind_caps_at_medium: bool = True
    no_anomaly_caps_at_low: bool = True


# Banned phrases that must never appear in explanations
BANNED_PHRASES = [
    "definitely caused",
    "will reach",
    "confirmed garbage burning",
    "confirmed agricultural burning",
    "confirmed waste burning",
    "confirmed forest fire",
    "predicts the exact source",
    "proves causation",
    "causation confirmed",
    "source identified as",
    "directly caused by",
    "is the cause of",
    "responsible for the pollution",
]


def check_banned_phrases(text: str) -> list[str]:
    """Check text for banned phrases, return list of found violations."""
    violations = []
    text_lower = text.lower()
    for phrase in BANNED_PHRASES:
        if phrase.lower() in text_lower:
            violations.append(phrase)
    return violations


def calculate_fire_cluster_score(cluster: FireCluster, config: ScoringConfig) -> ScoreBreakdownItem:
    """Calculate fire cluster factor score (max 20)."""
    count_points = 10.0 * min(1.0, cluster.detection_count / config.fire_count_ref)
    
    frp_points = 0.0
    detail_parts = [f"{cluster.detection_count} detections"]
    if cluster.total_frp is not None:
        frp_points = 10.0 * min(1.0, cluster.total_frp / config.fire_frp_ref)
        detail_parts.append(f"total FRP {cluster.total_frp:.1f} MW")
    else:
        detail_parts.append("FRP unavailable")
    
    total = count_points + frp_points
    detail = ", ".join(detail_parts)
    
    return ScoreBreakdownItem(
        factor="fire_cluster",
        points=round(total, 1),
        max_points=config.fire_cluster_max,
        detail=detail,
    )


def calculate_aq_anomaly_score(
    station: Optional[AirQualityRecord],
    config: ScoringConfig
) -> ScoreBreakdownItem:
    """Calculate AQ anomaly factor score (max 25)."""
    if station is None or station.is_anomaly is not True:
        if station is not None and station.is_anomaly is None:
            return ScoreBreakdownItem(
                factor="aq_anomaly",
                points=0.0,
                max_points=config.aq_anomaly_max,
                detail="Anomaly status unknown (no anomaly detection available)",
            )
        return ScoreBreakdownItem(
            factor="aq_anomaly",
            points=0.0,
            max_points=config.aq_anomaly_max,
            detail="No anomaly detected",
        )
    
    # Station is confirmed anomaly
    base = config.aq_base_points
    
    # Value-based additional points
    if station.parameter == "pm25":
        ref_low = config.aq_value_ref_low
        ref_high = config.aq_value_ref_high
    elif station.parameter == "pm10":
        ref_low = config.aq_pm10_ref_low
        ref_high = config.aq_pm10_ref_high
    else:
        ref_low = config.aq_value_ref_low
        ref_high = config.aq_value_ref_high
    
    # Clip value between ref_low and ref_high, normalize to 0-1
    value_norm = max(0.0, min(1.0, (station.value - ref_low) / (ref_high - ref_low)))
    value_points = 15.0 * value_norm
    
    total = base + value_points
    score_text = (
        f" (score {station.anomaly_score:.2f})"
        if station.anomaly_score is not None
        else ""
    )
    detail = f"{station.parameter.upper()} {station.value:.0f} µg/m³ flagged unusual{score_text}"
    
    return ScoreBreakdownItem(
        factor="aq_anomaly",
        points=round(total, 1),
        max_points=config.aq_anomaly_max,
        detail=detail,
    )


def calculate_distance_score(distance_km: float, config: ScoringConfig) -> ScoreBreakdownItem:
    """Calculate distance factor score (max 20)."""
    if distance_km <= config.full_score_distance_km:
        points = config.distance_max
    elif distance_km >= config.zero_score_distance_km:
        points = 0.0
    else:
        # Linear interpolation
        span = config.zero_score_distance_km - config.full_score_distance_km
        progress = (distance_km - config.full_score_distance_km) / span
        points = config.distance_max * (1.0 - progress)
    
    return ScoreBreakdownItem(
        factor="distance",
        points=round(points, 1),
        max_points=config.distance_max,
        detail=f"{distance_km:.1f} km from cluster centre to station",
    )


def calculate_wind_alignment_score(
    alignment: WindAlignment,
    angular_diff: Optional[float],
    wind_speed: Optional[float],
    config: ScoringConfig,
    wind_toward: Optional[float] = None,
    bearing: Optional[float] = None,
) -> ScoreBreakdownItem:
    """Calculate wind alignment factor score (max 20)."""
    if alignment == WindAlignment.UNKNOWN or wind_speed is None:
        return ScoreBreakdownItem(
            factor="wind_alignment",
            points=0.0,
            max_points=config.wind_max,
            detail="Wind data unavailable",
        )
    
    if wind_speed < 2.0:
        speed_factor = config.speed_factor_stagnant
        speed_desc = "stagnant"
    elif wind_speed < 10.0:
        speed_factor = config.speed_factor_low
        speed_desc = "light"
    else:
        speed_factor = config.speed_factor_normal
        speed_desc = "moderate/strong"
    
    if alignment == WindAlignment.POTENTIALLY_ALIGNED:
        align_factor = config.align_factor_excellent
    elif alignment == WindAlignment.WEAKLY_ALIGNED:
        # Could be good (≤30°) or fair (≤45°) or weak (≤60°)
        if angular_diff is not None:
            if angular_diff <= 30.0:
                align_factor = config.align_factor_good
            elif angular_diff <= 45.0:
                align_factor = config.align_factor_fair
            else:
                align_factor = config.align_factor_weak
        else:
            align_factor = config.align_factor_fair
    else:  # NOT_ALIGNED
        align_factor = config.align_factor_none
    
    total = config.wind_max * align_factor * speed_factor
    
    detail_parts = []
    if wind_toward is not None and bearing is not None and angular_diff is not None:
        detail_parts.append(
            f"Wind travels toward {wind_toward:.0f}°, station bearing {bearing:.0f}° "
            f"({angular_diff:.0f}° off)"
        )
    elif angular_diff is not None:
        detail_parts.append(f"Station bearing {angular_diff:.0f}° off downwind direction")
    else:
        detail_parts.append(f"Wind alignment: {alignment.value}")
    detail_parts.append(f"wind {speed_desc} ({wind_speed:.1f} km/h)")
    
    return ScoreBreakdownItem(
        factor="wind_alignment",
        points=round(total, 1),
        max_points=config.wind_max,
        detail="; ".join(detail_parts),
    )


def calculate_time_proximity_score(
    aq_time: str,
    latest_fire_time: str,
    config: ScoringConfig
) -> ScoreBreakdownItem:
    """Calculate time proximity factor score (max 10)."""
    from datetime import datetime, timezone
    
    def parse(t: str) -> datetime:
        if t.endswith("Z"):
            t = t[:-1] + "+00:00"
        return datetime.fromisoformat(t).astimezone(timezone.utc)
    
    try:
        aq_dt = parse(aq_time)
        fire_dt = parse(latest_fire_time)
        dt_hours = (aq_dt - fire_dt).total_seconds() / 3600.0
    except Exception:
        return ScoreBreakdownItem(
            factor="time_proximity",
            points=0.0,
            max_points=config.time_max,
            detail="Time parsing failed",
        )
    
    if dt_hours < -1.0:
        # AQ reading BEFORE fire detection
        return ScoreBreakdownItem(
            factor="time_proximity",
            points=0.0,
            max_points=config.time_max,
            detail=f"AQ reading {abs(dt_hours):.1f} h before latest fire detection",
        )
    elif dt_hours <= config.time_recent_hours:
        points = config.time_max
        detail = f"AQ reading {dt_hours:.1f} h after latest fire detection"
    elif dt_hours <= config.time_delayed_hours:
        # Linear decay from 10 to 3
        progress = (dt_hours - config.time_recent_hours) / (config.time_delayed_hours - config.time_recent_hours)
        points = config.time_max - progress * (config.time_max - config.time_delayed_min_points)
        detail = f"AQ reading {dt_hours:.1f} h after latest fire detection"
    else:
        points = 0.0
        detail = f"AQ reading {dt_hours:.1f} h after latest fire detection (beyond 24 h)"
    
    return ScoreBreakdownItem(
        factor="time_proximity",
        points=round(points, 1),
        max_points=config.time_max,
        detail=detail,
    )


def calculate_data_quality_score(
    fire_status: str,
    aq_status: str,
    weather_status: str,
    config: ScoringConfig
) -> ScoreBreakdownItem:
    """Calculate data quality factor score (max 5)."""
    # Statuses that count as "fresh"
    fresh_statuses = {"live", "cached"}
    
    score = config.data_quality_max
    details = []
    
    for name, status in [("fire", fire_status), ("air_quality", aq_status), ("weather", weather_status)]:
        if status not in fresh_statuses:
            score -= config.data_quality_penalty
            details.append(f"{name} not fresh ({status})")
    
    score = max(0.0, score)
    
    if not details:
        detail = "All three sources fresh"
    else:
        detail = "; ".join(details)
    
    return ScoreBreakdownItem(
        factor="data_quality",
        points=round(score, 1),
        max_points=config.data_quality_max,
        detail=detail,
    )


def determine_priority(
    total_score: float,
    cluster: FireCluster,
    station: Optional[AirQualityRecord],
    alignment: WindAlignment,
    distance_km: float,
    time_score: float,
    config: ScoringConfig,
    wind_unknown: bool = False,
    search_radius_km: Optional[float] = None,
) -> tuple[PriorityLevel, list[str], list[str]]:
    """Determine priority level with gating rules.
    
    Returns:
        Tuple of (priority, explanation, missing_evidence)
    """
    explanation = []
    missing_evidence = []
    
    # Gating rule 1: No station within radius -> insufficient_data
    if station is None:
        radius = search_radius_km if search_radius_km is not None else get_settings().search_radius_km
        return PriorityLevel.INSUFFICIENT_DATA, [
            "No air-quality station within search radius",
            "Insufficient sensor coverage — air quality is NOT assumed normal",
        ], [f"Insufficient sensor coverage — no air-quality station within {radius:g} km. Air quality is NOT assumed normal."]
    
    # Gating rule 2: No confirmed anomaly -> cap at low
    if station.is_anomaly is not True:
        missing_evidence.append("No confirmed air-quality anomaly (anomaly status unknown or not anomalous)")
        if config.no_anomaly_caps_at_low:
            return PriorityLevel.LOW, [
                "Fire cluster detected but no unusual air-quality observation at nearby station",
            ], missing_evidence
    
    # Gating rule 3: High requires all conditions
    if total_score >= config.high_threshold:
        can_be_high = True
        if config.high_requires_anomaly and station.is_anomaly is not True:
            can_be_high = False
            missing_evidence.append("High priority requires confirmed anomaly")
        if config.high_requires_distance_within_zero and distance_km > config.zero_score_distance_km:
            can_be_high = False
            missing_evidence.append(f"High priority requires distance ≤ {config.zero_score_distance_km} km")
        if config.high_requires_alignment and alignment not in (WindAlignment.POTENTIALLY_ALIGNED, WindAlignment.WEAKLY_ALIGNED):
            can_be_high = False
            missing_evidence.append(f"High priority requires at least weakly aligned wind (actual: {alignment.value})")
        if config.high_requires_time_score_positive and time_score <= 0:
            can_be_high = False
            missing_evidence.append("High priority requires AQ reading after fire detection")
        
        if can_be_high:
            priority = PriorityLevel.HIGH
            explanation.append("Potential relationship identified: nearby fire cluster, unusual air quality, and consistent wind conditions")
        else:
            priority = PriorityLevel.MEDIUM
            explanation.append("Some indicators present but not all high-priority criteria met")
    elif total_score >= config.medium_threshold:
        priority = PriorityLevel.MEDIUM
        explanation.append("Moderate investigation priority: some indicators of possible fire-smoke relationship")
    elif total_score >= config.low_threshold:
        priority = PriorityLevel.LOW
        explanation.append("Low investigation priority: limited evidence of fire-smoke relationship")
    else:
        priority = PriorityLevel.MINIMAL
        explanation.append("Minimal investigation priority: weak or no indicators")
    
    # Gating rule 4: Wind unknown -> cap at medium
    if wind_unknown and config.unknown_wind_caps_at_medium:
        if priority in (PriorityLevel.HIGH, PriorityLevel.MEDIUM):
            priority = PriorityLevel.MEDIUM
        missing_evidence.append("Wind conditions unknown (model-based wind not available for cluster location)")
    
    # Standard missing evidence items
    missing_evidence.extend([
        "Source of burning (agricultural/waste/forest) cannot be identified from satellite data",
        "PM2.5 anomaly may have other sources (traffic, industry, dust)",
        "Wind is model-based (not station observation); terrain, mixing, precipitation not modelled",
        "Satellite fire detections may miss small/cool fires or have geolocation uncertainty",
    ])
    
    return priority, explanation, missing_evidence


def calculate_priority_score(
    cluster: FireCluster,
    station: Optional[AirQualityRecord],
    distance_km: float,
    bearing: float,
    wind_from_deg: Optional[float],
    wind_speed_kmh: Optional[float],
    alignment: WindAlignment,
    angular_diff: Optional[float],
    aq_time: Optional[str],
    latest_fire_time: Optional[str],
    fire_freshness: str,
    aq_freshness: str,
    weather_freshness: str,
    search_radius_km: Optional[float] = None,
) -> tuple[Optional[float], list[ScoreBreakdownItem], PriorityLevel, list[str], list[str]]:
    """Main scoring function - calculates full priority score with breakdown.
    
    Returns:
        Tuple of (priority_score, score_breakdown, priority, explanation, missing_evidence)
    """
    config = ScoringConfig()
    
    # Calculate each factor
    breakdown = []
    
    # 1. Fire cluster
    breakdown.append(calculate_fire_cluster_score(cluster, config))
    
    # 2. AQ anomaly
    breakdown.append(calculate_aq_anomaly_score(station, config))
    
    # 3. Distance
    breakdown.append(calculate_distance_score(distance_km, config))
    
    # 4. Wind alignment
    wind_toward = wind_toward_deg(wind_from_deg) if wind_from_deg is not None else None
    breakdown.append(calculate_wind_alignment_score(
        alignment, angular_diff, wind_speed_kmh, config,
        wind_toward=wind_toward, bearing=bearing,
    ))
    
    # 5. Time proximity
    time_breakdown = calculate_time_proximity_score(aq_time, latest_fire_time, config) if aq_time and latest_fire_time else ScoreBreakdownItem(
        factor="time_proximity", points=0.0, max_points=config.time_max, detail="Time data unavailable"
    )
    breakdown.append(time_breakdown)
    
    # 6. Data quality
    breakdown.append(calculate_data_quality_score(fire_freshness, aq_freshness, weather_freshness, config))
    
    # Total score
    total_score = sum(b.points for b in breakdown)
    total_score = round(total_score, 1)
    
    # Determine priority with gating
    wind_unknown = (wind_from_deg is None or wind_speed_kmh is None)
    priority, explanation, missing_evidence = determine_priority(
        total_score, cluster, station, alignment, distance_km,
        time_breakdown.points, config, wind_unknown,
        search_radius_km=search_radius_km,
    )
    
    # For insufficient_data, score is null
    if priority == PriorityLevel.INSUFFICIENT_DATA:
        total_score = None
    
    return total_score, breakdown, priority, explanation, missing_evidence


def generate_recommendation(priority: PriorityLevel) -> str:
    """Generate recommendation based on priority."""
    recommendations = {
        PriorityLevel.HIGH: "Urgent verification required by relevant authority. Deploy ground monitoring if available.",
        PriorityLevel.MEDIUM: "Further verification recommended by relevant authority. Monitor air quality trends.",
        PriorityLevel.LOW: "Routine monitoring advised. Verify if local sources contribute.",
        PriorityLevel.MINIMAL: "No immediate action required. Continue routine surveillance.",
        PriorityLevel.INSUFFICIENT_DATA: "Further verification required by relevant authority. Air quality monitoring gap identified.",
    }
    return recommendations.get(priority, "Further verification required by the relevant authority.")


# Validate no banned phrases in generated explanations (for testing)
def validate_explanations(incidents: list[Incident]) -> list[str]:
    """Validate all incident explanations for banned phrases."""
    violations = []
    for inc in incidents:
        for exp in inc.explanation:
            found = check_banned_phrases(exp)
            if found:
                violations.append(f"Incident {inc.incident_id}: {found} in '{exp}'")
        for miss in inc.missing_evidence:
            found = check_banned_phrases(miss)
            if found:
                violations.append(f"Incident {inc.incident_id} missing_evidence: {found} in '{miss}'")
        if inc.recommendation:
            found = check_banned_phrases(inc.recommendation)
            if found:
                violations.append(f"Incident {inc.incident_id} recommendation: {found}")
    return violations
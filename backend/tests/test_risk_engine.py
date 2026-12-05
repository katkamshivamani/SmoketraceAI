"""Tests for ml/risk_engine.py priority scoring."""
from __future__ import annotations

import pytest
from datetime import datetime, timezone, timedelta

from app.ml.risk_engine import (
    ScoringConfig,
    calculate_fire_cluster_score,
    calculate_aq_anomaly_score,
    calculate_distance_score,
    calculate_wind_alignment_score,
    calculate_time_proximity_score,
    calculate_data_quality_score,
    determine_priority,
    calculate_priority_score,
    check_banned_phrases,
    BANNED_PHRASES,
)
from app.schemas import FireCluster, AirQualityRecord, WindAlignment, PriorityLevel, ScoreBreakdownItem


class TestScoringConfig:
    """Test scoring configuration."""
    
    def test_defaults(self):
        """Test default config values."""
        config = ScoringConfig()
        assert config.fire_cluster_max == 20.0
        assert config.aq_anomaly_max == 25.0
        assert config.distance_max == 20.0
        assert config.wind_max == 20.0
        assert config.time_max == 10.0
        assert config.data_quality_max == 5.0
        assert config.high_threshold == 70.0
        assert config.medium_threshold == 45.0
        assert config.low_threshold == 20.0


class TestFireClusterScore:
    """Test fire cluster factor scoring."""
    
    def test_max_points_both(self):
        """Max points when count >= 10 and FRP >= 100."""
        cluster = FireCluster(
            cluster_id="c1",
            centroid_lat=29.0,
            centroid_lon=77.0,
            detection_count=15,
            total_frp=150.0,
            max_frp=50.0,
        )
        config = ScoringConfig()
        result = calculate_fire_cluster_score(cluster, config)
        assert result.factor == "fire_cluster"
        assert result.max_points == 20.0
        assert result.points == 20.0  # 10 + 10
    
    def test_partial_count_only(self):
        """Points from count only when FRP missing."""
        cluster = FireCluster(
            cluster_id="c1",
            centroid_lat=29.0,
            centroid_lon=77.0,
            detection_count=5,
            total_frp=None,
        )
        config = ScoringConfig()
        result = calculate_fire_cluster_score(cluster, config)
        # 10 * min(1, 5/10) = 5.0
        assert result.points == 5.0
        assert "FRP unavailable" in result.detail
    
    def test_zero_points(self):
        """Zero detections -> zero points."""
        cluster = FireCluster(
            cluster_id="c1",
            centroid_lat=29.0,
            centroid_lon=77.0,
            detection_count=0,
            total_frp=0.0,
        )
        config = ScoringConfig()
        result = calculate_fire_cluster_score(cluster, config)
        assert result.points == 0.0


class TestAQAnomalyScore:
    """Test AQ anomaly factor scoring."""
    
    def test_confirmed_anomaly_pm25_high(self):
        """High PM2.5 anomaly -> high score."""
        station = AirQualityRecord(
            station_id="s1",
            latitude=29.0,
            longitude=77.0,
            parameter="pm25",
            value=185.0,
            unit="ug/m3",
            observation_time="2026-12-05T09:00:00Z",
            is_anomaly=True,
            anomaly_score=0.82,
        )
        config = ScoringConfig()
        result = calculate_aq_anomaly_score(station, config)
        assert result.factor == "aq_anomaly"
        assert result.max_points == 25.0
        # 10 base + 15 * clip((185-35)/(150-35), 0, 1) = 10 + 15 * 1.3 -> 10 + 15 = 25
        assert result.points == 25.0
    
    def test_no_anomaly(self):
        """No anomaly -> 0 points."""
        station = AirQualityRecord(
            station_id="s1",
            latitude=29.0,
            longitude=77.0,
            parameter="pm25",
            value=35.0,
            unit="ug/m3",
            observation_time="2026-12-05T09:00:00Z",
            is_anomaly=False,
        )
        config = ScoringConfig()
        result = calculate_aq_anomaly_score(station, config)
        assert result.points == 0.0
    
    def test_unknown_anomaly(self):
        """Unknown anomaly status -> 0 points with note."""
        station = AirQualityRecord(
            station_id="s1",
            latitude=29.0,
            longitude=77.0,
            parameter="pm25",
            value=100.0,
            unit="ug/m3",
            observation_time="2026-12-05T09:00:00Z",
            is_anomaly=None,
        )
        config = ScoringConfig()
        result = calculate_aq_anomaly_score(station, config)
        assert result.points == 0.0
        assert "unknown" in result.detail.lower()
    
    def test_none_station(self):
        """None station -> 0 points."""
        config = ScoringConfig()
        result = calculate_aq_anomaly_score(None, config)
        assert result.points == 0.0


class TestDistanceScore:
    """Test distance factor scoring."""
    
    def test_full_score_within_10km(self):
        """≤ 10 km -> full 20 points."""
        config = ScoringConfig()
        result = calculate_distance_score(5.0, config)
        assert result.points == 20.0
    
    def test_zero_score_beyond_50km(self):
        """≥ 50 km -> 0 points."""
        config = ScoringConfig()
        result = calculate_distance_score(60.0, config)
        assert result.points == 0.0
    
    def test_linear_interpolation(self):
        """Between 10-50 km -> linear."""
        config = ScoringConfig()
        # At 30 km (halfway), should be 10 points
        result = calculate_distance_score(30.0, config)
        assert result.points == 10.0


class TestWindAlignmentScore:
    """Test wind alignment factor scoring."""
    
    def test_potentially_aligned_good_speed(self):
        """Angle ≤20°, speed ≥10 -> max points."""
        config = ScoringConfig()
        result = calculate_wind_alignment_score(
            WindAlignment.POTENTIALLY_ALIGNED, 15.0, 15.0, config
        )
        # 20 * 1.0 * 1.0 = 20
        assert result.points == 20.0
    
    def test_weakly_aligned(self):
        """Angle 30-60° -> reduced points."""
        config = ScoringConfig()
        result = calculate_wind_alignment_score(
            WindAlignment.WEAKLY_ALIGNED, 45.0, 15.0, config
        )
        # 20 * 0.5 * 1.0 = 10
        assert result.points == 10.0
    
    def test_not_aligned(self):
        """Angle >60° -> 0 points."""
        config = ScoringConfig()
        result = calculate_wind_alignment_score(
            WindAlignment.NOT_ALIGNED, 90.0, 15.0, config
        )
        assert result.points == 0.0
    
    def test_stagnant_air(self):
        """Speed < 2 km/h -> speed factor 0.3."""
        config = ScoringConfig()
        result = calculate_wind_alignment_score(
            WindAlignment.POTENTIALLY_ALIGNED, 15.0, 1.0, config
        )
        # 20 * 1.0 * 0.3 = 6
        assert result.points == 6.0
    
    def test_unknown_wind(self):
        """Unknown wind -> 0 points."""
        config = ScoringConfig()
        result = calculate_wind_alignment_score(
            WindAlignment.UNKNOWN, None, None, config
        )
        assert result.points == 0.0
        assert "unavailable" in result.detail.lower()


class TestTimeProximityScore:
    """Test time proximity factor scoring."""
    
    def test_recent_reading(self):
        """AQ within 12h after fire -> 10 points."""
        config = ScoringConfig()
        fire_time = "2026-12-05T06:00:00Z"
        aq_time = "2026-12-05T12:00:00Z"  # 6h after
        result = calculate_time_proximity_score(aq_time, fire_time, config)
        assert result.points == 10.0
    
    def test_reading_before_fire(self):
        """AQ before fire -> 0 points with note."""
        config = ScoringConfig()
        fire_time = "2026-12-05T12:00:00Z"
        aq_time = "2026-12-05T06:00:00Z"  # 6h before
        result = calculate_time_proximity_score(aq_time, fire_time, config)
        assert result.points == 0.0
        assert "before" in result.detail.lower()
    
    def test_delayed_reading(self):
        """AQ 12-24h after -> linear decay 10 to 3."""
        config = ScoringConfig()
        fire_time = "2026-12-05T06:00:00Z"
        aq_time = "2026-12-06T06:00:00Z"  # 24h after
        result = calculate_time_proximity_score(aq_time, fire_time, config)
        assert result.points == 3.0
    
    def test_beyond_24h(self):
        """AQ >24h after -> 0 points."""
        config = ScoringConfig()
        fire_time = "2026-12-05T06:00:00Z"
        aq_time = "2026-12-07T06:00:00Z"  # 48h after
        result = calculate_time_proximity_score(aq_time, fire_time, config)
        assert result.points == 0.0


class TestDataQualityScore:
    """Test data quality factor scoring."""
    
    def test_all_fresh(self):
        """All sources live -> 5 points."""
        config = ScoringConfig()
        result = calculate_data_quality_score("live", "live", "live", config)
        assert result.points == 5.0
    
    def test_one_stale(self):
        """One delayed -> 3 points."""
        config = ScoringConfig()
        result = calculate_data_quality_score("delayed", "live", "live", config)
        assert result.points == 3.0
    
    def test_two_stale(self):
        """Two delayed -> 1 point."""
        config = ScoringConfig()
        result = calculate_data_quality_score("delayed", "delayed", "live", config)
        assert result.points == 1.0
    
    def test_all_unavailable(self):
        """All unavailable -> 0 points (min)."""
        config = ScoringConfig()
        result = calculate_data_quality_score("unavailable", "unavailable", "unavailable", config)
        assert result.points == 0.0


class TestDeterminePriority:
    """Test priority determination with gating rules."""
    
    def test_high_priority_all_conditions(self):
        """High score + all conditions -> high."""
        config = ScoringConfig()
        cluster = FireCluster(
            cluster_id="c1", centroid_lat=29.0, centroid_lon=77.0,
            detection_count=8, total_frp=96.5
        )
        station = AirQualityRecord(
            station_id="s1", latitude=28.7, longitude=77.2,
            parameter="pm25", value=185.0, unit="ug/m3",
            observation_time="2026-12-05T09:00:00Z", is_anomaly=True
        )
        priority, explanation, missing = determine_priority(
            total_score=78.0, cluster=cluster, station=station,
            alignment=WindAlignment.POTENTIALLY_ALIGNED, distance_km=11.4,
            time_score=10.0, config=config, wind_unknown=False
        )
        assert priority == PriorityLevel.HIGH
        assert len(explanation) > 0
    
    def test_no_anomaly_caps_at_low(self):
        """No confirmed anomaly -> capped at low."""
        config = ScoringConfig()
        cluster = FireCluster(
            cluster_id="c1", centroid_lat=29.0, centroid_lon=77.0,
            detection_count=8, total_frp=96.5
        )
        station = AirQualityRecord(
            station_id="s1", latitude=28.7, longitude=77.2,
            parameter="pm25", value=40.0, unit="ug/m3",
            observation_time="2026-12-05T09:00:00Z", is_anomaly=False
        )
        priority, explanation, missing = determine_priority(
            total_score=50.0, cluster=cluster, station=station,
            alignment=WindAlignment.POTENTIALLY_ALIGNED, distance_km=11.4,
            time_score=10.0, config=config, wind_unknown=False
        )
        assert priority == PriorityLevel.LOW
        assert any("anomaly" in m.lower() for m in missing)
    
    def test_unknown_wind_caps_at_medium(self):
        """Unknown wind -> capped at medium."""
        config = ScoringConfig()
        cluster = FireCluster(
            cluster_id="c1", centroid_lat=29.0, centroid_lon=77.0,
            detection_count=8, total_frp=96.5
        )
        station = AirQualityRecord(
            station_id="s1", latitude=28.7, longitude=77.2,
            parameter="pm25", value=185.0, unit="ug/m3",
            observation_time="2026-12-05T09:00:00Z", is_anomaly=True
        )
        priority, explanation, missing = determine_priority(
            total_score=80.0, cluster=cluster, station=station,
            alignment=WindAlignment.UNKNOWN, distance_km=11.4,
            time_score=10.0, config=config, wind_unknown=True
        )
        assert priority == PriorityLevel.MEDIUM
        assert any("wind" in m.lower() for m in missing)
    
    def test_insufficient_data_no_station(self):
        """No station -> insufficient_data."""
        config = ScoringConfig()
        cluster = FireCluster(
            cluster_id="c1", centroid_lat=25.0, centroid_lon=85.0,
            detection_count=5, total_frp=50.0
        )
        priority, explanation, missing = determine_priority(
            total_score=0, cluster=cluster, station=None,
            alignment=WindAlignment.UNKNOWN, distance_km=100,
            time_score=0, config=config, wind_unknown=True
        )
        assert priority == PriorityLevel.INSUFFICIENT_DATA
        assert any("coverage" in m.lower() for m in missing)


class TestBannedPhrases:
    """Test banned phrase detection."""
    
    def test_detects_banned_phrases(self):
        """Check banned phrases are detected."""
        text = "This definitely caused the pollution"
        violations = check_banned_phrases(text)
        assert "definitely caused" in violations
    
    def test_case_insensitive(self):
        """Detection is case insensitive."""
        text = "WILL REACH the station"
        violations = check_banned_phrases(text)
        assert "will reach" in violations
    
    def test_no_false_positives(self):
        """Normal text doesn't trigger."""
        text = "Potential relationship identified. Further verification required."
        violations = check_banned_phrases(text)
        assert len(violations) == 0
    
    def test_all_banned_phrases_defined(self):
        """All expected banned phrases are in the list."""
        expected = [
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
        for phrase in expected:
            assert phrase in BANNED_PHRASES


class TestCalculatePriorityScore:
    """Test full priority score calculation."""
    
    def test_aligned_scenario_high(self):
        """Aligned scenario produces high priority."""
        cluster = FireCluster(
            cluster_id="c1", centroid_lat=29.0, centroid_lon=77.0,
            detection_count=8, total_frp=96.5,
            last_observation_time="2026-12-05T08:30:00Z",
        )
        station = AirQualityRecord(
            station_id="s1", latitude=28.7, longitude=77.2,
            parameter="pm25", value=185.0, unit="ug/m3",
            observation_time="2026-12-05T09:00:00Z",
            is_anomaly=True, anomaly_score=0.82,
        )
        
        score, breakdown, priority, explanation, missing = calculate_priority_score(
            cluster=cluster,
            station=station,
            distance_km=11.4,
            bearing=155.0,
            wind_from_deg=340.0,
            wind_speed_kmh=14.0,
            alignment=WindAlignment.POTENTIALLY_ALIGNED,
            angular_diff=5.0,
            aq_time="2026-12-05T09:00:00Z",
            latest_fire_time="2026-12-05T08:30:00Z",
            fire_freshness="live",
            aq_freshness="live",
            weather_freshness="live",
        )
        
        assert priority == PriorityLevel.HIGH
        assert score is not None
        assert score >= 70.0
        assert abs(sum(b.points for b in breakdown) - score) < 0.1
        assert len(explanation) > 0
        assert causation_confirmed_false(explanation)
    
    def test_opposite_wind_not_high(self):
        """Opposite wind caps at medium/low."""
        cluster = FireCluster(
            cluster_id="c1", centroid_lat=29.0, centroid_lon=77.0,
            detection_count=8, total_frp=96.5,
            last_observation_time="2026-12-05T08:30:00Z",
        )
        station = AirQualityRecord(
            station_id="s1", latitude=28.7, longitude=77.2,
            parameter="pm25", value=185.0, unit="ug/m3",
            observation_time="2026-12-05T09:00:00Z",
            is_anomaly=True, anomaly_score=0.82,
        )
        
        # Wind from 160° (SSE) -> travels toward 340° (NNW), away from station at 155°
        score, breakdown, priority, explanation, missing = calculate_priority_score(
            cluster=cluster,
            station=station,
            distance_km=11.4,
            bearing=155.0,
            wind_from_deg=160.0,
            wind_speed_kmh=14.0,
            alignment=WindAlignment.NOT_ALIGNED,
            angular_diff=175.0,
            aq_time="2026-12-05T09:00:00Z",
            latest_fire_time="2026-12-05T08:30:00Z",
            fire_freshness="live",
            aq_freshness="live",
            weather_freshness="live",
        )
        
        assert priority != PriorityLevel.HIGH
        assert any("not_aligned" in m.lower() or "not aligned" in m.lower() for m in missing)
    
    def test_no_coverage_insufficient_data(self):
        """No station -> insufficient_data with score=None."""
        cluster = FireCluster(
            cluster_id="c1", centroid_lat=25.0, centroid_lon=85.0,
            detection_count=5, total_frp=50.0,
            last_observation_time="2026-12-05T08:30:00Z",
        )
        
        score, breakdown, priority, explanation, missing = calculate_priority_score(
            cluster=cluster,
            station=None,
            distance_km=100.0,
            bearing=0.0,
            wind_from_deg=None,
            wind_speed_kmh=None,
            alignment=WindAlignment.UNKNOWN,
            angular_diff=None,
            aq_time=None,
            latest_fire_time="2026-12-05T08:30:00Z",
            fire_freshness="live",
            aq_freshness="unavailable",
            weather_freshness="live",
        )
        
        assert priority == PriorityLevel.INSUFFICIENT_DATA
        assert score is None
        assert any("coverage" in m.lower() for m in missing)


def causation_confirmed_false(explanation: list[str]) -> bool:
    """Check that causation is never confirmed in explanations."""
    for exp in explanation:
        if "causation" in exp.lower() and "not" not in exp.lower() and "never" not in exp.lower():
            return False
    return True
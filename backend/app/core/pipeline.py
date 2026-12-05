"""Main analysis pipeline for SmokeTrace."""
from __future__ import annotations

import hashlib
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

from app.config import get_settings, parse_bbox
from app.core.cache import get_cache, cache_key
from app.core.freshness import build_source_freshness, FreshnessStatus, SourceType, evaluate_freshness
from app.core.geo import (
    haversine_km, initial_bearing_deg, wind_toward_deg, angular_difference_deg,
    classify_alignment, downwind_cone_polygon, cluster_hull, to_geojson_feature
)
from app.integration.fallbacks import fallback_cluster_fires, fallback_detect_anomalies, join_anomalies_to_readings
from app.integration.normalize import (
    normalize_fires, normalize_air_quality, normalize_weather,
    normalize_clusters, normalize_anomalies
)
from app.integration.registry import get_registry
from app.fixtures.demo_scenarios import get_demo_scenario
from app.ml.risk_engine import calculate_priority_score, generate_recommendation
from app.schemas import (
    FireDetection, AirQualityRecord, WeatherRecord, FireCluster, AnomalyRecord,
    Incident, PriorityLevel, WindAlignment, DataMode, Meta, SourceFreshness,
    IntegrationInfo, ClusterInfo, StationInfo, RelationshipInfo, GeoJSONFeature,
    IncidentGeometry, NearbyStation, MapLayers, IncidentsResponse, MapResponse,
    SummaryResponse
)

logger = logging.getLogger(__name__)


@dataclass
class AnalysisResult:
    """Result of analysis pipeline."""
    incidents: list[Incident]
    fires: list[FireDetection]
    clusters: list[FireCluster]
    stations: list[AirQualityRecord]  # Latest per station/param
    anomalies: list[AnomalyRecord]
    weather: list[WeatherRecord]
    meta: Meta


def run_analysis(
    bbox: Optional[str] = None,
    days: Optional[int] = None,
    mode: Optional[str] = None,
    scenario: Optional[str] = None,
    force_refresh: bool = False,
) -> AnalysisResult:
    """Run the complete analysis pipeline.
    
    Args:
        bbox: Bounding box string "west,south,east,north"
        days: Number of days of fire data to fetch
        mode: Data mode (auto|live|demo)
        scenario: Demo scenario name (aligned|opposite_wind|no_coverage)
        force_refresh: Bypass cache
    
    Returns:
        AnalysisResult with incidents and metadata
    """
    settings = get_settings()
    cache = get_cache()
    registry = get_registry()
    
    # Resolve parameters
    bbox = bbox or settings.default_bbox
    days = days or settings.default_days
    mode = mode or settings.data_mode
    scenario = scenario or "aligned"
    
    # Parse bbox
    try:
        bbox_tuple = parse_bbox(bbox)
    except ValueError as e:
        logger.warning(f"Invalid bbox '{bbox}': {e}, using default")
        bbox_tuple = parse_bbox(settings.default_bbox)
    
    # Cache key
    cache_key_str = cache_key(bbox, days, mode, scenario)
    
    # Check cache
    if not force_refresh:
        cached = cache.get(cache_key_str)
        if cached:
            logger.info(f"Cache hit for {cache_key_str}")
            import copy as _copy
            cached = _copy.deepcopy(cached)
            # Demo data keeps its demo labels; live-ish data is marked cached.
            if cached.meta.data_mode not in (DataMode.DEMO, DataMode.DEMO_FALLBACK):
                for src in cached.meta.sources.values():
                    src.status = FreshnessStatus.CACHED
                for inc in cached.incidents:
                    for key, val in inc.data_freshness.items():
                        if val != FreshnessStatus.UNAVAILABLE.value:
                            inc.data_freshness[key] = FreshnessStatus.CACHED.value
            return cached
    
    start_time = time.time()
    warnings_list = []
    data_mode = DataMode(mode)
    fetched_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    
    # --- Step 1: Fetch data ---
    fires_raw = []
    aq_raw = []
    weather_raw = []
    integration_sources = {
        "fire_clustering": "unavailable",
        "anomaly_detection": "unavailable",
        "fires": "unavailable",
        "air_quality": "unavailable",
        "weather": "unavailable",
    }
    
    if mode == "live" or (mode == "auto"):
        # Try live data (Person 1 functions may be sync or async)
        upstream_timeout = settings.upstream_timeout_seconds
        
        try:
            fires_func = registry.get("fires")
            if fires_func:
                fires_raw = registry.call_with_timeout(
                    "fires", bbox_tuple, days, timeout=upstream_timeout
                )
                integration_sources["fires"] = "person1"
            else:
                warnings_list.append("Person 1 fire service not available")
        except Exception as e:
            warnings_list.append(f"Fire fetch failed: {e}")
        
        try:
            aq_func = registry.get("air_quality")
            if aq_func:
                aq_raw = registry.call_with_timeout(
                    "air_quality", bbox_tuple, timeout=upstream_timeout
                )
                integration_sources["air_quality"] = "person1"
            else:
                warnings_list.append("Person 1 air quality service not available")
        except Exception as e:
            warnings_list.append(f"AQ fetch failed: {e}")
        
        # Weather is fetched per-cluster later
        if registry.get("weather"):
            integration_sources["weather"] = "person1"
        else:
            warnings_list.append("Person 1 weather service not available")
    
    # --- Step 2: Normalize ---
    def _normalize_sources(
        f_raw: Any, a_raw: Any, w_raw: Any
    ) -> tuple[list[FireDetection], list[AirQualityRecord], list[WeatherRecord], list[str]]:
        """Normalize a raw source triple and combine validation warnings."""
        f, f_warn = normalize_fires(f_raw)
        a, a_warn = normalize_air_quality(a_raw)
        w, w_warn = normalize_weather(w_raw)
        return f, a, w, f_warn + a_warn + w_warn
    
    fires, aq_readings, weather_records, norm_warnings = _normalize_sources(
        fires_raw, aq_raw, weather_raw
    )
    
    # Auto fallback to demo when live records are absent *or* all invalid.
    # Decide on normalized data so malformed upstream rows trigger the fallback.
    if mode == "auto" and (not fires or not aq_readings):
        logger.info("Auto mode: insufficient usable live data, falling back to demo")
        mode = "demo"
        data_mode = DataMode.DEMO_FALLBACK
        warnings_list.append("Live data unavailable or empty, using demo fallback scenario")
        demo = get_demo_scenario(scenario)
        fires, aq_readings, weather_records, norm_warnings = _normalize_sources(
            [f.model_dump() for f in demo["fires"]],
            [a.model_dump() for a in demo["air_quality"]],
            [w.model_dump() for w in demo["weather"]],
        )
        integration_sources["fires"] = "fallback"
        integration_sources["air_quality"] = "fallback"
        integration_sources["weather"] = "fallback"
    
    if mode == "demo":
        # Auto fallback above has already loaded and labelled the demo data.
        if data_mode != DataMode.DEMO_FALLBACK:
            demo = get_demo_scenario(scenario)
            fires, aq_readings, weather_records, norm_warnings = _normalize_sources(
                [f.model_dump() for f in demo["fires"]],
                [a.model_dump() for a in demo["air_quality"]],
                [w.model_dump() for w in demo["weather"]],
            )
            integration_sources["fires"] = "fallback"
            integration_sources["air_quality"] = "fallback"
            integration_sources["weather"] = "fallback"
            data_mode = DataMode.DEMO
    
    warnings_list.extend(norm_warnings)
    
    # Surface empty live results instead of silently returning nothing
    if data_mode == DataMode.LIVE:
        if not fires:
            warnings_list.append(
                "Person 1 returned no usable fire detections for this area/time window"
            )
        if not aq_readings:
            warnings_list.append(
                "Person 1 returned no usable air-quality readings for this area/time window"
            )
    
    # --- Step 3: Cluster fires ---
    clusters_raw = None
    cluster_func = registry.get("fire_clustering")
    if cluster_func:
        try:
            clusters_raw = registry.call_with_timeout(
                "fire_clustering",
                [f.model_dump() for f in fires],
                timeout=settings.upstream_timeout_seconds,
            )
            integration_sources["fire_clustering"] = "person2"
        except Exception as e:
            warnings_list.append(f"Person 2 clustering failed: {e}, using fallback")
            clusters_raw = None
    
    if clusters_raw is None:
        try:
            clusters, fallback_warnings = fallback_cluster_fires(fires)
            warnings_list.extend(fallback_warnings)
        except Exception as e:
            clusters = []
            warnings_list.append(f"Fallback clustering failed: {e}")
        integration_sources["fire_clustering"] = "fallback"
    else:
        try:
            clusters, norm_warnings = normalize_clusters(clusters_raw, fires)
            warnings_list.extend(norm_warnings)
        except Exception as e:
            clusters = []
            warnings_list.append(f"Cluster normalization failed: {e}")
    
    # --- Step 4: Detect anomalies ---
    anomalies_raw = None
    anomaly_func = registry.get("anomaly_detection")
    if anomaly_func:
        try:
            anomalies_raw = registry.call_with_timeout(
                "anomaly_detection",
                [a.model_dump() for a in aq_readings],
                timeout=settings.upstream_timeout_seconds,
            )
            integration_sources["anomaly_detection"] = "person2"
        except Exception as e:
            warnings_list.append(f"Person 2 anomaly detection failed: {e}, using fallback")
            anomalies_raw = None
    
    if anomalies_raw is None:
        try:
            anomalies, fallback_warnings = fallback_detect_anomalies(aq_readings)
            warnings_list.extend(fallback_warnings)
        except Exception as e:
            anomalies = []
            warnings_list.append(f"Fallback anomaly detection failed: {e}")
        integration_sources["anomaly_detection"] = "fallback"
    else:
        try:
            anomalies, norm_warnings = normalize_anomalies(anomalies_raw)
            warnings_list.extend(norm_warnings)
        except Exception as e:
            anomalies = []
            warnings_list.append(f"Anomaly normalization failed: {e}")
    
    # Join anomalies back to readings
    try:
        aq_readings = join_anomalies_to_readings(aq_readings, anomalies)
    except Exception as e:
        warnings_list.append(f"Anomaly join failed: {e}")
    
    # --- Step 5: Build incidents ---
    incidents = []
    wind_cache: dict[tuple[float, float], WeatherRecord] = {}
    clusters_processed = 0
    
    # Sort clusters by total_frp desc (for weather fetch limit)
    clusters_sorted = sorted(clusters, key=lambda c: (c.total_frp or 0), reverse=True)
    
    for cluster in clusters_sorted:
        clusters_processed += 1
        
        # Find nearby stations (one representative reading per station)
        nearby_by_station: dict[str, tuple[AirQualityRecord, float]] = {}
        for aq in aq_readings:
            dist = haversine_km(
                cluster.centroid_lat, cluster.centroid_lon,
                aq.latitude, aq.longitude
            )
            if dist > settings.search_radius_km:
                continue
            existing = nearby_by_station.get(aq.station_id)
            if existing is None or _prefer_reading(aq, existing[0]):
                nearby_by_station[aq.station_id] = (aq, dist)
        nearby_stations = list(nearby_by_station.values())
        
        # Sort by distance
        nearby_stations.sort(key=lambda x: x[1])
        
        if not nearby_stations:
            # No station within radius -> insufficient_data incident
            incident = _build_insufficient_data_incident(cluster, settings.search_radius_km)
            incidents.append(incident)
            continue
        
        # Get wind for cluster centroid (with caching; limited to top-FRP clusters)
        cluster_wind = _get_wind_for_cluster(
            cluster, weather_records, wind_cache, registry, settings, clusters_processed
        )
        # A record without wind components cannot support alignment
        if cluster_wind is not None and (
            cluster_wind.wind_direction_10m is None
            or cluster_wind.wind_speed_10m is None
        ):
            cluster_wind = None
        if clusters_processed == settings.max_clusters_weather + 1:
            warnings_list.append(
                f"Weather lookup limited to the top {settings.max_clusters_weather} "
                "clusters by FRP; remaining clusters scored without wind data"
            )
        allow_station_wind = clusters_processed <= settings.max_clusters_weather
        
        # Score each nearby station, keep best
        best_incident = None
        best_score = -1
        other_nearby = []
        
        for aq, dist in nearby_stations:
            # Wind preference: cluster centroid -> station location -> unknown
            if cluster_wind is not None:
                wind_record = cluster_wind
                wind_source = "cluster_centroid"
            elif allow_station_wind:
                wind_record = _get_wind_for_station(
                    aq, weather_records, wind_cache, registry, settings
                )
                wind_source = "station" if wind_record else "unavailable"
            else:
                wind_record = None
                wind_source = "unavailable"
            
            wind_from = wind_record.wind_direction_10m if wind_record else None
            wind_speed = wind_record.wind_speed_10m if wind_record else None
            wind_toward = wind_toward_deg(wind_from) if wind_from is not None else None
            
            bearing = initial_bearing_deg(
                cluster.centroid_lat, cluster.centroid_lon,
                aq.latitude, aq.longitude
            )
            
            angular_diff = None
            alignment = WindAlignment.UNKNOWN
            if wind_toward is not None:
                angular_diff = angular_difference_deg(bearing, wind_toward)
                alignment = classify_alignment(angular_diff, wind_speed)
            
            # Get latest fire time from cluster
            latest_fire_time = cluster.last_observation_time
            aq_time = aq.observation_time
            
            # Real freshness for the explainable data-quality factor
            fire_status = evaluate_freshness(
                SourceType.FIRE, latest_fire_time, fetched_at
            )[0].value
            aq_status = evaluate_freshness(
                SourceType.AIR_QUALITY, aq_time, fetched_at
            )[0].value
            weather_status = (
                evaluate_freshness(
                    SourceType.WEATHER, wind_record.observation_time, fetched_at
                )[0].value
                if wind_record else FreshnessStatus.UNAVAILABLE.value
            )
            
            # Calculate score
            score, breakdown, priority, explanation, missing_evidence = calculate_priority_score(
                cluster=cluster,
                station=aq,
                distance_km=dist,
                bearing=bearing,
                wind_from_deg=wind_from,
                wind_speed_kmh=wind_speed,
                alignment=alignment,
                angular_diff=angular_diff,
                aq_time=aq_time,
                latest_fire_time=latest_fire_time,
                fire_freshness=fire_status,
                aq_freshness=aq_status,
                weather_freshness=weather_status,
                search_radius_km=settings.search_radius_km,
            )
            
            if score is not None and score > best_score:
                if best_incident:
                    other_nearby.append(NearbyStation(
                        station_id=best_incident.station.station_id,
                        distance_km=best_incident.relationship.distance_km,
                        is_anomaly=best_incident.station.is_anomaly,
                    ))
                best_score = score
                best_incident = _build_incident(
                    cluster=cluster,
                    station=aq,
                    dist=dist,
                    bearing=bearing,
                    wind_from=wind_from,
                    wind_toward=wind_toward,
                    wind_speed=wind_speed,
                    wind_source=wind_source,
                    angular_diff=angular_diff,
                    alignment=alignment,
                    score=score,
                    breakdown=breakdown,
                    priority=priority,
                    explanation=explanation,
                    missing_evidence=missing_evidence,
                    latest_fire_time=latest_fire_time,
                    aq_time=aq_time,
                )
            else:
                other_nearby.append(NearbyStation(
                    station_id=aq.station_id,
                    distance_km=dist,
                    is_anomaly=aq.is_anomaly,
                ))
        
        if best_incident:
            best_station_id = best_incident.station.station_id if best_incident.station else None
            other_nearby = [
                s for s in other_nearby
                if s.station_id != best_station_id
            ]
            best_incident.other_nearby_stations = other_nearby
            incidents.append(best_incident)
    
    # Sort incidents: priority rank, then score desc
    priority_order = {
        PriorityLevel.HIGH: 5,
        PriorityLevel.MEDIUM: 4,
        PriorityLevel.LOW: 3,
        PriorityLevel.MINIMAL: 2,
        PriorityLevel.INSUFFICIENT_DATA: 1,
    }
    incidents.sort(key=lambda i: (priority_order.get(i.priority, 0), i.priority_score or 0), reverse=True)
    
    # Report wind gaps accurately (weather is fetched per cluster, not globally)
    incidents_missing_wind = [
        inc for inc in incidents
        if inc.relationship is not None
        and inc.relationship.wind_source_location == "unavailable"
    ]
    if incidents_missing_wind and integration_sources["weather"] != "unavailable":
        if not weather_records:
            integration_sources["weather"] = "unavailable"
        warnings_list.append(
            "Weather data unavailable for one or more clusters; wind alignment could not be assessed"
        )
    
    # --- Step 6: Build meta ---
    meta = _build_meta(
        fires=fires,
        aq_readings=aq_readings,
        weather_records=weather_records,
        clusters=clusters,
        anomalies=anomalies,
        data_mode=data_mode,
        integration_sources=integration_sources,
        warnings_list=warnings_list,
        fetched_at=fetched_at,
    )
    
    # Align incident-level freshness labels with meta source statuses
    fire_status = meta.sources["fire"].status.value
    aq_status = meta.sources["air_quality"].status.value
    weather_status = meta.sources["weather"].status.value
    for inc in incidents:
        if inc.priority == PriorityLevel.INSUFFICIENT_DATA:
            inc.data_freshness = {
                "fire": fire_status,
                "air_quality": FreshnessStatus.UNAVAILABLE.value,
                "weather": FreshnessStatus.UNAVAILABLE.value,
            }
        else:
            has_wind = bool(
                inc.relationship
                and inc.relationship.wind_source_location != "unavailable"
            )
            inc.data_freshness = {
                "fire": fire_status,
                "air_quality": aq_status,
                "weather": weather_status if has_wind else FreshnessStatus.UNAVAILABLE.value,
            }
    
    # --- Step 7: Cache result ---
    result = AnalysisResult(
        incidents=incidents,
        fires=fires,
        clusters=clusters,
        stations=aq_readings,
        anomalies=anomalies,
        weather=weather_records,
        meta=meta,
    )
    
    cache.set(cache_key_str, result, settings.cache_ttl_seconds)
    
    logger.info(f"Analysis complete in {time.time() - start_time:.2f}s: {len(incidents)} incidents")
    
    return result


def _prefer_reading(candidate: AirQualityRecord, current: AirQualityRecord) -> bool:
    """Return True if candidate is a better per-station representative reading.

    Preference order: confirmed anomaly > higher anomaly score > more recent.
    """
    cand_anom = candidate.is_anomaly is True
    curr_anom = current.is_anomaly is True
    if cand_anom != curr_anom:
        return cand_anom
    cand_score = candidate.anomaly_score if candidate.anomaly_score is not None else -1.0
    curr_score = current.anomaly_score if current.anomaly_score is not None else -1.0
    if cand_score != curr_score:
        return cand_score > curr_score
    return (candidate.observation_time or "") > (current.observation_time or "")


def _fetch_weather_at(
    lat: float,
    lon: float,
    weather_records: list[WeatherRecord],
    wind_cache: dict[tuple[float, float], WeatherRecord],
    registry,
    settings,
) -> Optional[WeatherRecord]:
    """Fetch weather for a coordinate, reusing the grid cache and fetched records."""
    grid_lat = round(lat / settings.wind_cache_grid) * settings.wind_cache_grid
    grid_lon = round(lon / settings.wind_cache_grid) * settings.wind_cache_grid
    cache_key = (grid_lat, grid_lon)
    
    if cache_key in wind_cache:
        return wind_cache[cache_key]
    
    # Reuse a weather record already fetched for this grid cell
    for wr in weather_records:
        if abs(wr.latitude - grid_lat) < 0.01 and abs(wr.longitude - grid_lon) < 0.01:
            wind_cache[cache_key] = wr
            return wr
    
    weather_func = registry.get("weather")
    if weather_func:
        try:
            weather_raw = registry.call_with_timeout(
                "weather",
                lat,
                lon,
                timeout=settings.upstream_timeout_seconds,
            )
            if weather_raw:
                weather_list, _ = normalize_weather(weather_raw)
                if weather_list:
                    record = weather_list[0]
                    # A record without wind components cannot support alignment
                    if record.wind_direction_10m is None or record.wind_speed_10m is None:
                        return None
                    wind_cache[cache_key] = record
                    weather_records.append(record)
                    return record
        except Exception as e:
            logger.debug(f"Weather fetch failed at ({lat}, {lon}): {e}")
    
    return None


def _get_wind_for_cluster(
    cluster: FireCluster,
    weather_records: list[WeatherRecord],
    wind_cache: dict[tuple[float, float], WeatherRecord],
    registry,
    settings,
    cluster_index: int,
) -> Optional[WeatherRecord]:
    """Get wind for cluster centroid with caching and fallback."""
    # Limit weather fetches to max_clusters_weather highest FRP clusters
    if cluster_index > settings.max_clusters_weather:
        return None
    
    return _fetch_weather_at(
        cluster.centroid_lat, cluster.centroid_lon,
        weather_records, wind_cache, registry, settings,
    )


def _get_wind_for_station(
    station: AirQualityRecord,
    weather_records: list[WeatherRecord],
    wind_cache: dict[tuple[float, float], WeatherRecord],
    registry,
    settings,
) -> Optional[WeatherRecord]:
    """Fallback wind at the station location when centroid weather is unavailable."""
    return _fetch_weather_at(
        station.latitude, station.longitude,
        weather_records, wind_cache, registry, settings,
    )


def _build_incident(
    cluster: FireCluster,
    station: AirQualityRecord,
    dist: float,
    bearing: float,
    wind_from: Optional[float],
    wind_toward: Optional[float],
    wind_speed: Optional[float],
    wind_source: str,
    angular_diff: Optional[float],
    alignment: WindAlignment,
    score: float,
    breakdown: list,
    priority: PriorityLevel,
    explanation: list[str],
    missing_evidence: list[str],
    latest_fire_time: Optional[str],
    aq_time: str,
) -> Incident:
    """Build full incident object."""
    import hashlib
    
    # Deterministic incident ID
    id_string = f"{cluster.cluster_id}|{station.station_id}|{cluster.centroid_lat:.4f},{cluster.centroid_lon:.4f}"
    incident_id = "inc-" + hashlib.sha1(id_string.encode()).hexdigest()[:8]
    
    # Geometry
    link_line = to_geojson_feature(
        None,  # Will create LineString manually
        {
            "incident_id": incident_id,
            "cluster_id": cluster.cluster_id,
            "station_id": station.station_id,
        }
    )
    # Create actual LineString
    from shapely.geometry import LineString
    line = LineString([
        (cluster.centroid_lon, cluster.centroid_lat),
        (station.longitude, station.latitude),
    ])
    link_line = to_geojson_feature(line, link_line["properties"])
    
    # Downwind cone
    cone_feature = None
    if wind_toward is not None and wind_speed is not None:
        length_km = min(100.0, wind_speed * 6.0)  # 6 hours max travel
        cone_poly = downwind_cone_polygon(
            cluster.centroid_lat, cluster.centroid_lon,
            wind_toward, length_km
        )
        cone_feature = to_geojson_feature(cone_poly, {
            "incident_id": incident_id,
            "wind_toward": wind_toward,
            "wind_speed_kmh": wind_speed,
            "length_km": length_km,
        })
    
    # Cluster info
    cluster_info = ClusterInfo(
        cluster_id=cluster.cluster_id,
        centroid_lat=cluster.centroid_lat,
        centroid_lon=cluster.centroid_lon,
        detection_count=cluster.detection_count,
        total_frp=cluster.total_frp,
        radius_km=cluster.radius_km,
        first_observation_time=cluster.first_observation_time,
        last_observation_time=cluster.last_observation_time,
    )
    
    # Station info
    station_info = StationInfo(
        station_id=station.station_id,
        station_name=station.station_name,
        latitude=station.latitude,
        longitude=station.longitude,
        parameter=station.parameter,
        value=station.value,
        unit=station.unit,
        observation_time=station.observation_time,
        is_anomaly=station.is_anomaly,
        anomaly_score=station.anomaly_score,
    )
    
    # Relationship
    relationship = RelationshipInfo(
        distance_km=round(dist, 1),
        bearing_cluster_to_station_deg=round(bearing, 1),
        wind_from_deg=round(wind_from, 1) if wind_from is not None else None,
        wind_toward_deg=round(wind_toward, 1) if wind_toward is not None else None,
        wind_speed_kmh=round(wind_speed, 1) if wind_speed is not None else None,
        angular_difference_deg=round(angular_diff, 1) if angular_diff is not None else None,
        time_difference_hours=round(
            (datetime.fromisoformat(aq_time.replace("Z", "+00:00")) -
             datetime.fromisoformat(latest_fire_time.replace("Z", "+00:00"))).total_seconds() / 3600.0, 1
        ) if latest_fire_time and aq_time else None,
        wind_source_location=wind_source,
    )
    
    # Geometry container
    geometry = IncidentGeometry(
        link_line=link_line,
        downwind_cone=cone_feature,
    )
    
    # Data freshness (simplified)
    data_freshness = {
        "fire": "live",
        "air_quality": "live",
        "weather": "live" if wind_from is not None else "unavailable",
    }
    
    return Incident(
        incident_id=incident_id,
        priority=priority,
        priority_score=score,
        score_breakdown=breakdown,
        fire_cluster_detected=True,
        air_quality_anomaly_detected=station.is_anomaly is True,
        wind_alignment=alignment,
        causation_confirmed=False,
        explanation=explanation,
        missing_evidence=missing_evidence,
        recommendation=generate_recommendation(priority),
        cluster=cluster_info,
        station=station_info,
        relationship=relationship,
        other_nearby_stations=[],
        geometry=geometry,
        data_freshness=data_freshness,
    )


def _build_insufficient_data_incident(cluster: FireCluster, search_radius: float) -> Incident:
    """Build incident for cluster with no nearby station."""
    import hashlib
    
    id_string = f"{cluster.cluster_id}|none|{cluster.centroid_lat:.4f},{cluster.centroid_lon:.4f}"
    incident_id = "inc-" + hashlib.sha1(id_string.encode()).hexdigest()[:8]
    
    cluster_info = ClusterInfo(
        cluster_id=cluster.cluster_id,
        centroid_lat=cluster.centroid_lat,
        centroid_lon=cluster.centroid_lon,
        detection_count=cluster.detection_count,
        total_frp=cluster.total_frp,
        radius_km=cluster.radius_km,
        first_observation_time=cluster.first_observation_time,
        last_observation_time=cluster.last_observation_time,
    )
    
    geometry = IncidentGeometry(
        link_line=None,
        downwind_cone=None,
    )
    
    return Incident(
        incident_id=incident_id,
        priority=PriorityLevel.INSUFFICIENT_DATA,
        priority_score=None,
        score_breakdown=[],
        fire_cluster_detected=True,
        air_quality_anomaly_detected=False,
        wind_alignment=WindAlignment.UNKNOWN,
        causation_confirmed=False,
        explanation=[
            f"Fire cluster detected ({cluster.detection_count} detections)",
            f"No air-quality station within {search_radius} km",
            "Air quality is NOT assumed normal — insufficient sensor coverage",
        ],
        missing_evidence=[
            f"Insufficient sensor coverage — no air-quality station within {search_radius} km. Air quality is NOT assumed normal.",
            "Source of burning (agricultural/waste/forest) cannot be identified from satellite data",
            "Wind conditions unknown for this location",
        ],
        recommendation="Further verification required by the relevant authority. Air quality monitoring gap identified.",
        cluster=cluster_info,
        station=None,
        relationship=None,
        other_nearby_stations=[],
        geometry=geometry,
        data_freshness={"fire": "live", "air_quality": "unavailable", "weather": "unavailable"},
    )


def _build_meta(
    fires: list[FireDetection],
    aq_readings: list[AirQualityRecord],
    weather_records: list[WeatherRecord],
    clusters: list[FireCluster],
    anomalies: list[AnomalyRecord],
    data_mode: DataMode,
    integration_sources: dict[str, str],
    warnings_list: list[str],
    fetched_at: str,
) -> Meta:
    """Build response metadata."""
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    
    # Source freshness
    fire_latest = max((f.observation_time for f in fires), default=None)
    aq_latest = max((a.observation_time for a in aq_readings), default=None)
    weather_latest = max((w.observation_time for w in weather_records), default=None)
    
    sources = {
        "fire": build_source_freshness(
            SourceType.FIRE, "NASA_FIRMS", fires,
            latest_observation_time=fire_latest, fetched_at=fetched_at,
            is_cached=False, is_demo=(data_mode in (DataMode.DEMO, DataMode.DEMO_FALLBACK))
        ),
        "air_quality": build_source_freshness(
            SourceType.AIR_QUALITY, "OpenAQ", aq_readings,
            latest_observation_time=aq_latest, fetched_at=fetched_at,
            is_cached=False, is_demo=(data_mode in (DataMode.DEMO, DataMode.DEMO_FALLBACK))
        ),
        "weather": build_source_freshness(
            SourceType.WEATHER, "Open-Meteo", weather_records,
            latest_observation_time=weather_latest, fetched_at=fetched_at,
            is_cached=False, is_demo=(data_mode in (DataMode.DEMO, DataMode.DEMO_FALLBACK))
        ),
    }
    
    integration = IntegrationInfo(
        fire_clustering=integration_sources["fire_clustering"],
        anomaly_detection=integration_sources["anomaly_detection"],
        fires=integration_sources["fires"],
        air_quality=integration_sources["air_quality"],
        weather=integration_sources["weather"],
    )
    
    return Meta(
        generated_at=now,
        data_mode=data_mode,
        sources=sources,
        integration=integration,
        warnings=warnings_list,
    )


# --- Map and summary helpers ---

def build_map_response(result: AnalysisResult) -> MapResponse:
    """Build map layers from analysis result."""
    # Fire points
    fire_points = []
    for f in result.fires:
        from shapely.geometry import Point
        pt = Point(f.longitude, f.latitude)
        fire_points.append(to_geojson_feature(pt, {
            "frp": f.frp,
            "confidence": f.confidence,
            "observation_time": f.observation_time,
            "source": f.source,
        }))
    
    # Fire clusters
    fire_clusters = []
    for c in result.clusters:
        # Build hull from valid point dicts (Person 2 may use alternate keys)
        hull_points: list[tuple[float, float]] = []
        if c.points:
            for p in c.points:
                if not isinstance(p, dict):
                    continue
                try:
                    p_lat = float(p.get("latitude", p.get("lat")))
                    p_lon = float(p.get("longitude", p.get("lon", p.get("lng"))))
                except (TypeError, ValueError):
                    continue
                if -90 <= p_lat <= 90 and -180 <= p_lon <= 180:
                    hull_points.append((p_lat, p_lon))
        
        if hull_points:
            hull = cluster_hull(hull_points)
        else:
            # Just centroid point buffered
            from shapely.geometry import Point
            hull = Point(c.centroid_lon, c.centroid_lat).buffer(0.01)
        
        fire_clusters.append(to_geojson_feature(hull, {
            "cluster_id": c.cluster_id,
            "detection_count": c.detection_count,
            "total_frp": c.total_frp,
            "radius_km": c.radius_km,
            "first_observation_time": c.first_observation_time,
            "last_observation_time": c.last_observation_time,
        }))
    
    # Stations (one marker per station, representative reading)
    stations = []
    station_reps: dict[str, AirQualityRecord] = {}
    for aq in result.stations:
        existing = station_reps.get(aq.station_id)
        if existing is None or _prefer_reading(aq, existing):
            station_reps[aq.station_id] = aq
    for aq in station_reps.values():
        from shapely.geometry import Point
        pt = Point(aq.longitude, aq.latitude)
        stations.append(to_geojson_feature(pt, {
            "station_id": aq.station_id,
            "station_name": aq.station_name,
            "parameter": aq.parameter,
            "value": aq.value,
            "unit": aq.unit,
            "observation_time": aq.observation_time,
            "is_anomaly": aq.is_anomaly,
            "anomaly_score": aq.anomaly_score,
        }))
    
    # Incident links
    incident_links = []
    for inc in result.incidents:
        if inc.geometry and inc.geometry.link_line:
            link = inc.geometry.link_line.model_dump() if hasattr(inc.geometry.link_line, "model_dump") else dict(inc.geometry.link_line)
            props = dict(link.get("properties") or {})
            props.update({
                "priority": inc.priority.value if hasattr(inc.priority, "value") else inc.priority,
                "priority_score": inc.priority_score,
                "wind_alignment": inc.wind_alignment.value if hasattr(inc.wind_alignment, "value") else inc.wind_alignment,
                "causation_confirmed": inc.causation_confirmed,
                "distance_km": inc.relationship.distance_km if inc.relationship else None,
                "station_name": inc.station.station_name if inc.station else None,
                "parameter": inc.station.parameter if inc.station else None,
                "value": inc.station.value if inc.station else None,
                "unit": inc.station.unit if inc.station else None,
                "observation_time": inc.station.observation_time if inc.station else None,
                "data_status": result.meta.data_mode.value if hasattr(result.meta.data_mode, "value") else result.meta.data_mode,
            })
            link["properties"] = props
            incident_links.append(link)
    
    # Downwind cones
    downwind_cones = []
    for inc in result.incidents:
        if inc.geometry and inc.geometry.downwind_cone:
            cone = inc.geometry.downwind_cone.model_dump() if hasattr(inc.geometry.downwind_cone, "model_dump") else dict(inc.geometry.downwind_cone)
            props = dict(cone.get("properties") or {})
            props.update({
                "priority": inc.priority.value if hasattr(inc.priority, "value") else inc.priority,
                "priority_score": inc.priority_score,
            })
            cone["properties"] = props
            downwind_cones.append(cone)
    
    layers = MapLayers(
        fire_points={"type": "FeatureCollection", "features": fire_points},
        fire_clusters={"type": "FeatureCollection", "features": fire_clusters},
        stations={"type": "FeatureCollection", "features": stations},
        incident_links={"type": "FeatureCollection", "features": incident_links},
        downwind_cones={"type": "FeatureCollection", "features": downwind_cones},
    )
    
    return MapResponse(layers=layers)


def build_summary_response(result: AnalysisResult) -> SummaryResponse:
    """Build summary from analysis result."""
    counts = {p: 0 for p in PriorityLevel}
    for inc in result.incidents:
        counts[inc.priority] += 1
    
    top_incident = result.incidents[0] if result.incidents else None
    
    return SummaryResponse(
        totals={
            "fires": len(result.fires),
            "clusters": len(result.clusters),
            "stations": len(set(a.station_id for a in result.stations)),
            "anomalies": len([a for a in result.anomalies if a.is_anomaly]),
            "incidents": len(result.incidents),
        },
        top_incident=top_incident,
        counts_by_priority=counts,
        last_updated=result.meta.generated_at,
    )


# Import datetime for _build_incident
from datetime import datetime
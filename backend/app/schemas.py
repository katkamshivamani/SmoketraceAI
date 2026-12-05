"""Pydantic schemas = API contract for SmokeTrace backend."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Generic, Literal, Optional, TypeVar
from pydantic import BaseModel, Field, field_validator


class DataMode(str, Enum):
    """Data mode for API responses."""
    AUTO = "auto"
    LIVE = "live"
    DEMO = "demo"
    DEMO_FALLBACK = "demo_fallback"


class FreshnessStatus(str, Enum):
    """Source freshness status."""
    LIVE = "live"
    DELAYED = "delayed"
    CACHED = "cached"
    HISTORICAL = "historical"
    UNAVAILABLE = "unavailable"
    DEMO = "demo"


class PriorityLevel(str, Enum):
    """Incident priority levels."""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    MINIMAL = "minimal"
    INSUFFICIENT_DATA = "insufficient_data"


class WindAlignment(str, Enum):
    """Wind alignment classification."""
    POTENTIALLY_ALIGNED = "potentially_aligned"
    WEAKLY_ALIGNED = "weakly_aligned"
    NOT_ALIGNED = "not_aligned"
    UNKNOWN = "unknown"


class IntegrationSource(str, Enum):
    """Source of integration function."""
    PERSON1 = "person1"
    PERSON2 = "person2"
    FALLBACK = "fallback"
    UNAVAILABLE = "unavailable"


# --- Input schemas (what we receive from Person 1/2) ---

class FireDetection(BaseModel):
    """Fire detection record from NASA FIRMS."""
    source: str = "NASA_FIRMS"
    latitude: float
    longitude: float
    observation_time: str  # ISO-8601 UTC ending in Z
    frp: Optional[float] = None
    confidence: Optional[str] = None
    # Optional extra fields (preserved)
    station_name: Optional[str] = None
    fetched_at: Optional[str] = None
    provider_id: Optional[str] = None
    raw: Optional[dict] = None
    
    @field_validator("latitude")
    @classmethod
    def validate_lat(cls, v: float) -> float:
        if not -90 <= v <= 90:
            raise ValueError("latitude must be in [-90, 90]")
        return v
    
    @field_validator("longitude")
    @classmethod
    def validate_lon(cls, v: float) -> float:
        if not -180 <= v <= 180:
            raise ValueError("longitude must be in [-180, 180]")
        return v


class AirQualityRecord(BaseModel):
    """Air quality record from OpenAQ."""
    source: str = "OpenAQ"
    station_id: str
    latitude: float
    longitude: float
    parameter: str  # pm25, pm10
    value: float
    unit: str = "ug/m3"
    observation_time: str  # ISO-8601 UTC ending in Z
    station_name: Optional[str] = None
    fetched_at: Optional[str] = None
    provider_id: Optional[str] = None
    raw: Optional[dict] = None
    # Added by pipeline when joining anomalies
    is_anomaly: Optional[bool] = None
    anomaly_score: Optional[float] = None
    
    @field_validator("latitude")
    @classmethod
    def validate_lat(cls, v: float) -> float:
        if not -90 <= v <= 90:
            raise ValueError("latitude must be in [-90, 90]")
        return v
    
    @field_validator("longitude")
    @classmethod
    def validate_lon(cls, v: float) -> float:
        if not -180 <= v <= 180:
            raise ValueError("longitude must be in [-180, 180]")
        return v


class WeatherRecord(BaseModel):
    """Weather record from Open-Meteo."""
    source: str = "Open-Meteo"
    latitude: float
    longitude: float
    wind_speed_10m: Optional[float] = None  # km/h
    wind_direction_10m: Optional[float] = None  # degrees from north (wind FROM)
    observation_time: str  # ISO-8601 UTC ending in Z
    fetched_at: Optional[str] = None
    provider_id: Optional[str] = None
    raw: Optional[dict] = None
    
    @field_validator("latitude")
    @classmethod
    def validate_lat(cls, v: float) -> float:
        if not -90 <= v <= 90:
            raise ValueError("latitude must be in [-90, 90]")
        return v
    
    @field_validator("longitude")
    @classmethod
    def validate_lon(cls, v: float) -> float:
        if not -180 <= v <= 180:
            raise ValueError("longitude must be in [-180, 180]")
        return v


# --- Person 2 outputs ---

class FireCluster(BaseModel):
    """Fire cluster from DBSCAN clustering."""
    cluster_id: str
    centroid_lat: float
    centroid_lon: float
    detection_count: int
    total_frp: Optional[float] = None
    max_frp: Optional[float] = None
    first_observation_time: Optional[str] = None
    last_observation_time: Optional[str] = None
    radius_km: Optional[float] = None
    points: Optional[list[dict]] = None
    
    @field_validator("centroid_lat")
    @classmethod
    def validate_lat(cls, v: float) -> float:
        if not -90 <= v <= 90:
            raise ValueError("latitude must be in [-90, 90]")
        return v
    
    @field_validator("centroid_lon")
    @classmethod
    def validate_lon(cls, v: float) -> float:
        if not -180 <= v <= 180:
            raise ValueError("longitude must be in [-180, 180]")
        return v


class AnomalyRecord(BaseModel):
    """Anomaly record from Isolation Forest."""
    station_id: str
    parameter: str
    value: float
    observation_time: str
    is_anomaly: Optional[bool] = None
    anomaly_score: Optional[float] = None  # 0-1, higher = more unusual
    method: str = "isolation_forest"


# --- Output schemas (what Person 4 consumes) ---

class ScoreBreakdownItem(BaseModel):
    """Single factor in priority score breakdown."""
    factor: str
    points: float
    max_points: float
    detail: str


class SourceFreshness(BaseModel):
    """Freshness info for a data source."""
    status: FreshnessStatus
    latest_observation_time: Optional[str] = None
    fetched_at: Optional[str] = None
    age_minutes: Optional[float] = None
    record_count: int = 0
    provider: str


class IntegrationInfo(BaseModel):
    """Which implementation was used for each component."""
    fire_clustering: IntegrationSource
    anomaly_detection: IntegrationSource
    fires: IntegrationSource
    air_quality: IntegrationSource
    weather: IntegrationSource


class Meta(BaseModel):
    """Response metadata envelope."""
    generated_at: str
    data_mode: DataMode
    sources: dict[str, SourceFreshness]
    integration: IntegrationInfo
    warnings: list[str] = Field(default_factory=list)
    disclaimer: str = "Investigation-support only. Potential relationships are not proof of causation."


class StationInfo(BaseModel):
    """Station info in incident."""
    station_id: str
    station_name: Optional[str] = None
    latitude: float
    longitude: float
    parameter: str
    value: float
    unit: str = "ug/m3"
    observation_time: str
    is_anomaly: Optional[bool] = None
    anomaly_score: Optional[float] = None


class ClusterInfo(BaseModel):
    """Cluster info in incident."""
    cluster_id: str
    centroid_lat: float
    centroid_lon: float
    detection_count: int
    total_frp: Optional[float] = None
    radius_km: Optional[float] = None
    first_observation_time: Optional[str] = None
    last_observation_time: Optional[str] = None


class RelationshipInfo(BaseModel):
    """Geospatial/temporal relationship between cluster and station."""
    distance_km: float
    bearing_cluster_to_station_deg: float
    wind_from_deg: Optional[float] = None
    wind_toward_deg: Optional[float] = None
    wind_speed_kmh: Optional[float] = None
    angular_difference_deg: Optional[float] = None
    time_difference_hours: Optional[float] = None
    wind_source_location: Literal["cluster_centroid", "station", "unavailable"]


class GeoJSONFeature(BaseModel):
    """GeoJSON Feature."""
    type: Literal["Feature"] = "Feature"
    geometry: dict[str, Any]
    properties: dict[str, Any] = Field(default_factory=dict)


class IncidentGeometry(BaseModel):
    """Geometry objects for incident map display."""
    link_line: Optional[GeoJSONFeature] = None
    downwind_cone: Optional[GeoJSONFeature] = None


class NearbyStation(BaseModel):
    """Other nearby stations."""
    station_id: str
    distance_km: float
    is_anomaly: Optional[bool] = None


class Incident(BaseModel):
    """Full incident object for frontend."""
    incident_id: str
    priority: PriorityLevel
    priority_score: Optional[float] = None
    score_breakdown: list[ScoreBreakdownItem] = Field(default_factory=list)
    fire_cluster_detected: bool
    air_quality_anomaly_detected: bool
    wind_alignment: WindAlignment
    causation_confirmed: bool = False
    explanation: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    recommendation: str = "Further verification required by the relevant authority."
    cluster: Optional[ClusterInfo] = None
    station: Optional[StationInfo] = None
    relationship: Optional[RelationshipInfo] = None
    other_nearby_stations: list[NearbyStation] = Field(default_factory=list)
    geometry: Optional[IncidentGeometry] = None
    data_freshness: dict[str, Any] = Field(default_factory=dict)


class IncidentsResponse(BaseModel):
    """Response for /api/incidents."""
    incidents: list[Incident]
    counts: dict[PriorityLevel, int] = Field(default_factory=dict)


class MapLayers(BaseModel):
    """Map layers for /api/map."""
    fire_points: dict[str, Any]  # FeatureCollection
    fire_clusters: dict[str, Any]
    stations: dict[str, Any]
    incident_links: dict[str, Any]
    downwind_cones: dict[str, Any]


class SummaryResponse(BaseModel):
    """Summary for /api/summary."""
    totals: dict[str, int]
    top_incident: Optional[Incident] = None
    counts_by_priority: dict[PriorityLevel, int]
    last_updated: str


class HealthResponse(BaseModel):
    """Health check response."""
    status: Literal["ok"] = "ok"
    version: str = "1.0.0"
    data_mode_default: DataMode = DataMode.AUTO
    uptime_seconds: float


class SourcesStatusResponse(BaseModel):
    """Sources status response."""
    sources: dict[str, SourceFreshness]
    integration: IntegrationInfo


class FiresResponse(BaseModel):
    """Fires response."""
    fires: list[FireDetection]


class ClustersResponse(BaseModel):
    """Clusters response."""
    clusters: list[FireCluster]


class StationSummary(BaseModel):
    """Station summary with latest readings."""
    station_id: str
    station_name: Optional[str] = None
    latitude: float
    longitude: float
    readings: list[AirQualityRecord] = Field(default_factory=list)
    latest_pm25: Optional[float] = None
    latest_pm10: Optional[float] = None
    is_anomaly: Optional[bool] = None
    anomaly_score: Optional[float] = None


class StationsResponse(BaseModel):
    """Stations response."""
    stations: list[StationSummary]


class AnomaliesResponse(BaseModel):
    """Anomalies response."""
    anomalies: list[AnomalyRecord]


class WeatherResponse(BaseModel):
    """Weather response."""
    weather: Optional[WeatherRecord] = None


class MapResponse(BaseModel):
    """Map response."""
    layers: MapLayers


class RefreshResponse(BaseModel):
    """Cache refresh response."""
    refreshed: bool = True
    cleared_entries: int = 0


# --- Envelope models ---

T = TypeVar('T')

class Envelope(BaseModel, Generic[T]):
    """Standard API envelope."""
    data: T
    meta: Meta


# Type aliases for response models
IncidentsEnvelope = Envelope[IncidentsResponse]
MapEnvelope = Envelope[MapResponse]
SummaryEnvelope = Envelope[SummaryResponse]
HealthEnvelope = Envelope[HealthResponse]
SourcesStatusEnvelope = Envelope[SourcesStatusResponse]
FiresEnvelope = Envelope[FiresResponse]
ClustersEnvelope = Envelope[ClustersResponse]
StationsEnvelope = Envelope[StationsResponse]
AnomaliesEnvelope = Envelope[AnomaliesResponse]
WeatherEnvelope = Envelope[WeatherResponse]
RefreshEnvelope = Envelope[RefreshResponse]
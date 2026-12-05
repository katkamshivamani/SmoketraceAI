from datetime import datetime, timezone
from typing import Any, Dict, Generic, List, Literal, Optional, TypeVar, Union
from pydantic import BaseModel, Field, field_validator
import pandas as pd


class FireRecord(BaseModel):
    source: str = Field(description="Data provider source name (e.g. NASA_FIRMS, VIIRS_NOAA20_NRT)")
    latitude: float = Field(..., ge=-90.0, le=90.0, description="Latitude in WGS84 decimal degrees")
    longitude: float = Field(..., ge=-180.0, le=180.0, description="Longitude in WGS84 decimal degrees")
    observation_time: datetime = Field(description="UTC timestamp of satellite detection")
    frp: Optional[float] = Field(default=None, description="Fire Radiative Power in MW")
    confidence: str = Field(default="nominal", description="Normalized confidence: low | nominal | high")
    confidence_raw: Optional[Union[str, int, float]] = Field(default=None, description="Raw provider confidence value")
    satellite: Optional[str] = Field(default=None, description="Satellite identifier (e.g. NOAA-20, Suomi-NPP)")
    instrument: Optional[str] = Field(default=None, description="Sensor instrument (e.g. VIIRS, MODIS)")
    daynight: Optional[str] = Field(default=None, description="D = Day, N = Night")
    raw: Dict[str, Any] = Field(default_factory=dict, description="Original raw provider fields")

    @field_validator("observation_time", mode="before")
    @classmethod
    def ensure_utc(cls, v: Any) -> datetime:
        if isinstance(v, str):
            dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
        elif isinstance(v, datetime):
            dt = v
        else:
            raise ValueError(f"Invalid datetime format: {v}")
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)


class AirQualityRecord(BaseModel):
    source: str = Field(default="OpenAQ", description="Data provider source name")
    station_id: str = Field(..., description="Unique station or location identifier")
    station_name: Optional[str] = Field(default=None, description="Human readable station name")
    latitude: float = Field(..., ge=-90.0, le=90.0, description="Latitude in WGS84 decimal degrees")
    longitude: float = Field(..., ge=-180.0, le=180.0, description="Longitude in WGS84 decimal degrees")
    parameter: str = Field(..., description="Pollutant parameter: pm25 or pm10")
    value: float = Field(..., description="Pollutant concentration value")
    unit: str = Field(default="ug/m3", description="Concentration unit (normalized to ug/m3)")
    observation_time: datetime = Field(description="UTC timestamp of ground measurement")
    fetched_at: datetime = Field(description="UTC timestamp when measurement was fetched")
    provider_ids: Dict[str, Any] = Field(default_factory=dict, description="Provider IDs (e.g. location_id, sensor_id)")
    raw: Dict[str, Any] = Field(default_factory=dict, description="Original raw provider fields")

    @field_validator("observation_time", "fetched_at", mode="before")
    @classmethod
    def ensure_utc(cls, v: Any) -> datetime:
        if isinstance(v, str):
            dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
        elif isinstance(v, datetime):
            dt = v
        else:
            raise ValueError(f"Invalid datetime format: {v}")
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)


class WeatherRecord(BaseModel):
    source: str = Field(default="Open-Meteo", description="Data provider source name")
    latitude: float = Field(..., ge=-90.0, le=90.0, description="Latitude in WGS84 decimal degrees")
    longitude: float = Field(..., ge=-180.0, le=180.0, description="Longitude in WGS84 decimal degrees")
    wind_speed_10m: float = Field(..., description="Wind speed at 10m height in km/h")
    wind_direction_10m: float = Field(..., ge=0.0, le=360.0, description="Meteorological wind direction FROM which wind blows (degrees)")
    wind_toward_deg: float = Field(..., ge=0.0, le=360.0, description="Derived direction TOWARD which wind blows ((dir + 180) % 360)")
    temperature_2m: Optional[float] = Field(default=None, description="2m Temperature in Celsius")
    precipitation: Optional[float] = Field(default=None, description="Precipitation in mm")
    observation_time: datetime = Field(description="UTC model/forecast timestamp")
    fetched_at: datetime = Field(description="UTC timestamp when data was fetched")
    hourly: Optional[List[Dict[str, Any]]] = Field(default=None, description="Hourly time-series for surrounding hours")
    raw: Dict[str, Any] = Field(default_factory=dict, description="Original raw provider fields")

    @field_validator("observation_time", "fetched_at", mode="before")
    @classmethod
    def ensure_utc(cls, v: Any) -> datetime:
        if isinstance(v, str):
            dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
        elif isinstance(v, datetime):
            dt = v
        else:
            raise ValueError(f"Invalid datetime format: {v}")
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)


StatusType = Literal["live", "delayed", "cached", "unavailable", "historical", "mock"]


class SourceMeta(BaseModel):
    source: str = Field(..., description="Name of the data source")
    fetched_at: datetime = Field(..., description="UTC timestamp when fetch operation occurred")
    status: StatusType = Field(..., description="Data status: live | delayed | cached | unavailable | historical | mock")
    newest_observation_time: Optional[datetime] = Field(default=None, description="Timestamp of the newest record in dataset")
    age_minutes: Optional[float] = Field(default=None, description="Age in minutes of newest record relative to fetched_at")
    record_count: int = Field(default=0, description="Number of valid records returned")
    dropped_count: int = Field(default=0, description="Number of invalid/duplicate records dropped during cleaning")
    warnings: List[str] = Field(default_factory=list, description="Warnings or issues encountered during fetch/cleaning")
    error: Optional[str] = Field(default=None, description="Error message if fetch failed")
    message: Optional[str] = Field(default=None, description="Human readable status message")

    @field_validator("fetched_at", "newest_observation_time", mode="before")
    @classmethod
    def ensure_utc(cls, v: Any) -> Optional[datetime]:
        if v is None:
            return None
        if isinstance(v, str):
            dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
        elif isinstance(v, datetime):
            dt = v
        else:
            raise ValueError(f"Invalid datetime format: {v}")
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)


T = TypeVar("T", FireRecord, AirQualityRecord, WeatherRecord)


class FetchResult(BaseModel, Generic[T]):
    records: List[T] = Field(default_factory=list, description="List of standardized observation records")
    meta: SourceMeta = Field(..., description="Metadata concerning the fetch operation and quality")

    def to_dataframe(self) -> pd.DataFrame:
        """
        Convert records to a pandas DataFrame with datetimes parsed as tz-aware UTC.
        Returns an empty DataFrame if no records are present.
        """
        if not self.records:
            return pd.DataFrame()

        data = [r.model_dump() for r in self.records]
        df = pd.DataFrame(data)

        # Convert datetime columns to UTC tz-aware pandas DatetimeIndex
        datetime_cols = ["observation_time", "fetched_at", "acq_datetime"]
        for col in datetime_cols:
            if col in df.columns:
                df[col] = pd.to_datetime(df[col], utc=True)

        return df


class DataSnapshot(BaseModel):
    bbox: List[float] = Field(..., description="Bounding box [west, south, east, north]")
    fires: FetchResult[FireRecord] = Field(..., description="Satellite fire detections")
    air_quality: FetchResult[AirQualityRecord] = Field(..., description="Ground air quality measurements")
    weather: FetchResult[WeatherRecord] = Field(..., description="Weather measurements for stations/cluster points")
    generated_at: datetime = Field(..., description="UTC timestamp when snapshot was constructed")

    @field_validator("generated_at", mode="before")
    @classmethod
    def ensure_utc(cls, v: Any) -> datetime:
        if isinstance(v, str):
            dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
        elif isinstance(v, datetime):
            dt = v
        else:
            raise ValueError(f"Invalid datetime format: {v}")
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)

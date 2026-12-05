"""Pure geospatial and wind math functions for SmokeTrace.

All functions are pure, typed, and unit-testable.
Uses Shapely for geometry operations.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from shapely.geometry import LineString, Point, Polygon, MultiPoint, mapping
from shapely.ops import transform
import pyproj

# Earth radius in km (WGS84 mean)
EARTH_RADIUS_KM = 6371.0088


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance between two points in km.
    
    Uses haversine formula with R = 6371.0088 km (WGS84 mean radius).
    """
    # Convert to radians
    lat1_r = math.radians(lat1)
    lon1_r = math.radians(lon1)
    lat2_r = math.radians(lat2)
    lon2_r = math.radians(lon2)
    
    dlat = lat2_r - lat1_r
    dlon = lon2_r - lon1_r
    
    a = (math.sin(dlat / 2) ** 2 +
         math.cos(lat1_r) * math.cos(lat2_r) * math.sin(dlon / 2) ** 2)
    c = 2 * math.asin(min(1.0, math.sqrt(a)))
    
    return EARTH_RADIUS_KM * c


def initial_bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate initial bearing from point 1 to point 2 in degrees (0-360).
    
    Returns bearing clockwise from true north.
    """
    lat1_r = math.radians(lat1)
    lat2_r = math.radians(lat2)
    dlon_r = math.radians(lon2 - lon1)
    
    y = math.sin(dlon_r) * math.cos(lat2_r)
    x = (math.cos(lat1_r) * math.sin(lat2_r) -
         math.sin(lat1_r) * math.cos(lat2_r) * math.cos(dlon_r))
    
    bearing = math.degrees(math.atan2(y, x))
    return (bearing + 360.0) % 360.0


def wind_toward_deg(wind_from_deg: float) -> float:
    """Convert wind direction FROM to direction TO (travel direction).
    
    Open-Meteo reports wind direction as WHERE THE WIND BLOWS FROM.
    Smoke travels in the opposite direction.
    """
    return (wind_from_deg + 180.0) % 360.0


def angular_difference_deg(a: float, b: float) -> float:
    """Smallest angular difference between two bearings in degrees (0-180)."""
    diff = abs(a - b) % 360.0
    return min(diff, 360.0 - diff)


def classify_alignment(angle_deg: float, speed_kmh: Optional[float]) -> WindAlignment:
    """Classify wind alignment based on angle and speed.
    
    Args:
        angle_deg: Angular difference between wind travel direction and cluster->station bearing
        speed_kmh: Wind speed in km/h (None if unknown)
    
    Returns:
        WindAlignment enum value
    """
    if speed_kmh is None:
        return WindAlignment.UNKNOWN
    
    if speed_kmh < 2.0:
        # Stagnant air - at best weakly aligned if angle <= 45
        return WindAlignment.WEAKLY_ALIGNED if angle_deg <= 45.0 else WindAlignment.NOT_ALIGNED
    
    if angle_deg <= 30.0:
        return WindAlignment.POTENTIALLY_ALIGNED
    elif angle_deg <= 60.0:
        return WindAlignment.WEAKLY_ALIGNED
    else:
        return WindAlignment.NOT_ALIGNED


def destination_point(lat: float, lon: float, bearing_deg: float, distance_km: float) -> tuple[float, float]:
    """Calculate destination point given start, bearing, and distance.
    
    Uses spherical earth approximation.
    Returns (lat, lon) in degrees.
    """
    lat_r = math.radians(lat)
    lon_r = math.radians(lon)
    bearing_r = math.radians(bearing_deg)
    angular_dist = distance_km / EARTH_RADIUS_KM
    
    lat2_r = math.asin(
        math.sin(lat_r) * math.cos(angular_dist) +
        math.cos(lat_r) * math.sin(angular_dist) * math.cos(bearing_r)
    )
    lon2_r = lon_r + math.atan2(
        math.sin(bearing_r) * math.sin(angular_dist) * math.cos(lat_r),
        math.cos(angular_dist) - math.sin(lat_r) * math.sin(lat2_r)
    )
    
    return (math.degrees(lat2_r), (math.degrees(lon2_r) + 540) % 360 - 180)


def downwind_cone_polygon(
    lat: float,
    lon: float,
    wind_toward: float,
    length_km: float,
    half_angle_deg: float = 30.0,
    steps: int = 12
) -> Polygon:
    """Create a downwind cone polygon from a point.
    
    Args:
        lat, lon: Origin point (cluster centroid)
        wind_toward: Wind travel direction in degrees (0-360)
        length_km: Length of cone in km
        half_angle_deg: Half-angle of cone in degrees (default 30 = 60 degree spread)
        steps: Number of vertices for the arc (default 12)
    
    Returns:
        Shapely Polygon in WGS84 (lon, lat) coordinates
    """
    # Start with origin point
    coords = [(lon, lat)]
    
    # Generate arc points
    start_bearing = (wind_toward - half_angle_deg) % 360
    end_bearing = (wind_toward + half_angle_deg) % 360
    
    # Handle wraparound
    if start_bearing > end_bearing:
        bearings = list(range(int(start_bearing), 360)) + list(range(0, int(end_bearing) + 1))
    else:
        bearings = list(range(int(start_bearing), int(end_bearing) + 1))
    
    # Subsample to get 'steps' points
    if len(bearings) > steps:
        step_size = len(bearings) / steps
        bearings = [bearings[int(i * step_size)] for i in range(steps)]
    
    for bearing in bearings:
        dest_lat, dest_lon = destination_point(lat, lon, bearing, length_km)
        coords.append((dest_lon, dest_lat))
    
    # Close the polygon
    coords.append((lon, lat))
    
    return Polygon(coords)


def cluster_hull(points: list[tuple[float, float]]) -> Polygon:
    """Create convex hull of cluster points, buffered if < 3 points.
    
    Args:
        points: List of (lat, lon) tuples
    
    Returns:
        Shapely Polygon (convex hull, buffered ~0.5 km if < 3 points)
    """
    if not points:
        # Return empty polygon
        return Polygon()
    
    # Convert to (lon, lat) for Shapely
    shapely_points = [Point(lon, lat) for lat, lon in points]
    
    if len(shapely_points) == 1:
        # Buffer single point by ~0.5 km (approx 0.0045 degrees at equator)
        # Use a more accurate buffer by projecting
        return _buffer_point_meters(shapely_points[0], 500)
    elif len(shapely_points) == 2:
        # LineString between two points, buffered
        line = LineString(shapely_points)
        return _buffer_line_meters(line, 500)
    else:
        # Convex hull of multiple points
        mp = MultiPoint(shapely_points)
        hull = mp.convex_hull
        if hull.geom_type == "Point":
            return _buffer_point_meters(hull, 500)
        elif hull.geom_type == "LineString":
            return _buffer_line_meters(hull, 500)
        return hull


def _buffer_point_meters(point: Point, meters: float) -> Polygon:
    """Buffer a point by meters using local azimuthal equidistant projection."""
    # Create projection centered on the point
    proj = pyproj.Transformer.from_crs(
        "EPSG:4326",
        f"+proj=aeqd +lat_0={point.y} +lon_0={point.x} +datum=WGS84 +units=m",
        always_xy=True
    )
    
    # Project, buffer, project back
    def project(x, y, z=None):
        return proj.transform(x, y)
    
    def unproject(x, y, z=None):
        return proj.transform(x, y, direction=pyproj.enums.TransformDirection.INVERSE)
    
    projected = transform(project, point)
    buffered = projected.buffer(meters)
    return transform(unproject, buffered)


def _buffer_line_meters(line: LineString, meters: float) -> Polygon:
    """Buffer a linestring by meters using local projection."""
    # Use centroid for projection center
    centroid = line.centroid
    proj = pyproj.Transformer.from_crs(
        "EPSG:4326",
        f"+proj=aeqd +lat_0={centroid.y} +lon_0={centroid.x} +datum=WGS84 +units=m",
        always_xy=True
    )
    
    def project(x, y, z=None):
        return proj.transform(x, y)
    
    def unproject(x, y, z=None):
        return proj.transform(x, y, direction=pyproj.enums.TransformDirection.INVERSE)
    
    projected = transform(project, line)
    buffered = projected.buffer(meters)
    return transform(unproject, buffered)


def to_geojson_feature(geom: Any, properties: Optional[dict] = None) -> dict:
    """Convert Shapely geometry to GeoJSON Feature dict.
    
    Ensures coordinates are in [longitude, latitude] order.
    """
    if geom is None or geom.is_empty:
        return {
            "type": "Feature",
            "geometry": None,
            "properties": properties or {}
        }
    
    geojson = mapping(geom)
    # Convert tuples to lists for JSON serialization
    def tuples_to_lists(obj):
        if isinstance(obj, tuple):
            return list(obj)
        elif isinstance(obj, list):
            return [tuples_to_lists(item) for item in obj]
        elif isinstance(obj, dict):
            return {k: tuples_to_lists(v) for k, v in obj.items()}
        return obj
    
    geojson = tuples_to_lists(geojson)
    
    return {
        "type": "Feature",
        "geometry": geojson,
        "properties": properties or {}
    }


# Import WindAlignment for use in classify_alignment
from app.schemas import WindAlignment
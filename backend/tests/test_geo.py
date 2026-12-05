"""Tests for core/geo.py geospatial functions."""
from __future__ import annotations

import math
import pytest
from shapely.geometry import Point, LineString, Polygon

from app.core.geo import (
    haversine_km,
    initial_bearing_deg,
    wind_toward_deg,
    angular_difference_deg,
    classify_alignment,
    destination_point,
    downwind_cone_polygon,
    cluster_hull,
    to_geojson_feature,
)
from app.schemas import WindAlignment


class TestHaversine:
    """Test haversine distance calculation."""
    
    def test_delhi_to_mumbai(self):
        """Delhi to Mumbai ~1150 km."""
        # Delhi: 28.6139 N, 77.2090 E
        # Mumbai: 19.0760 N, 72.8777 E
        dist = haversine_km(28.6139, 77.2090, 19.0760, 72.8777)
        assert 1135 <= dist <= 1165, f"Expected ~1150 km, got {dist:.1f} km"
    
    def test_same_point(self):
        """Distance from point to itself is 0."""
        dist = haversine_km(12.9, 77.5, 12.9, 77.5)
        assert dist == 0.0
    
    def test_symmetric(self):
        """Distance is symmetric."""
        d1 = haversine_km(10.0, 20.0, 30.0, 40.0)
        d2 = haversine_km(30.0, 40.0, 10.0, 20.0)
        assert abs(d1 - d2) < 0.001
    
    def test_known_distance(self):
        """Test with known distance: equator 1 degree = ~111 km."""
        dist = haversine_km(0, 0, 0, 1)
        assert 110.5 <= dist <= 111.5


class TestBearing:
    """Test initial bearing calculation."""
    
    def test_north(self):
        """Bearing from south to north is 0°."""
        bearing = initial_bearing_deg(0, 0, 1, 0)
        assert abs(bearing - 0.0) < 1.0
    
    def test_east(self):
        """Bearing from west to east is 90°."""
        bearing = initial_bearing_deg(0, 0, 0, 1)
        assert abs(bearing - 90.0) < 1.0
    
    def test_south(self):
        """Bearing from north to south is 180°."""
        bearing = initial_bearing_deg(1, 0, 0, 0)
        assert abs(bearing - 180.0) < 1.0
    
    def test_west(self):
        """Bearing from east to west is 270°."""
        bearing = initial_bearing_deg(0, 1, 0, 0)
        assert abs(bearing - 270.0) < 1.0
    
    def test_northeast(self):
        """Bearing to NE is ~45°."""
        bearing = initial_bearing_deg(0, 0, 1, 1)
        assert 44 <= bearing <= 46


class TestWindDirection:
    """Test wind direction conversions."""
    
    def test_wind_toward(self):
        """Wind FROM 340° (NNW) travels TO 160° (SSE)."""
        assert wind_toward_deg(340.0) == 160.0
    
    def test_wind_toward_wraparound(self):
        """Wind FROM 10° travels TO 190°."""
        assert wind_toward_deg(10.0) == 190.0
    
    def test_wind_toward_south(self):
        """Wind FROM 180° travels TO 0°."""
        assert wind_toward_deg(180.0) == 0.0
    
    def test_angular_difference(self):
        """Angular difference calculation."""
        assert angular_difference_deg(10, 350) == 20.0
        assert angular_difference_deg(0, 180) == 180.0
        assert angular_difference_deg(90, 90) == 0.0
        assert angular_difference_deg(350, 10) == 20.0
        assert angular_difference_deg(160, 340) == 180.0


class TestAlignmentClassification:
    """Test wind alignment classification."""
    
    def test_potentially_aligned(self):
        """Angle ≤ 30° with good speed -> potentially_aligned."""
        result = classify_alignment(20.0, 10.0)
        assert result == WindAlignment.POTENTIALLY_ALIGNED
    
    def test_weakly_aligned_30_to_60(self):
        """Angle 30-60° -> weakly_aligned."""
        result = classify_alignment(45.0, 10.0)
        assert result == WindAlignment.WEAKLY_ALIGNED
    
    def test_not_aligned(self):
        """Angle > 60° -> not_aligned."""
        result = classify_alignment(90.0, 10.0)
        assert result == WindAlignment.NOT_ALIGNED
    
    def test_stagnant_air_weakly(self):
        """Speed < 2 km/h, angle ≤ 45° -> weakly_aligned."""
        result = classify_alignment(30.0, 1.0)
        assert result == WindAlignment.WEAKLY_ALIGNED
    
    def test_stagnant_air_not_aligned(self):
        """Speed < 2 km/h, angle > 45° -> not_aligned."""
        result = classify_alignment(60.0, 1.0)
        assert result == WindAlignment.NOT_ALIGNED
    
    def test_unknown_wind(self):
        """None speed -> unknown."""
        result = classify_alignment(20.0, None)
        assert result == WindAlignment.UNKNOWN


class TestDestinationPoint:
    """Test destination point calculation."""
    
    def test_north(self):
        """Move 111 km north from equator -> ~1° latitude."""
        lat, lon = destination_point(0, 0, 0, 111)
        assert abs(lat - 1.0) < 0.1
        assert abs(lon - 0.0) < 0.1
    
    def test_east(self):
        """Move 111 km east from equator -> ~1° longitude."""
        lat, lon = destination_point(0, 0, 90, 111)
        assert abs(lat - 0.0) < 0.1
        assert abs(lon - 1.0) < 0.1


class TestDownwindCone:
    """Test downwind cone polygon generation."""
    
    def test_cone_valid_polygon(self):
        """Cone produces valid polygon."""
        cone = downwind_cone_polygon(29.0, 77.0, 160.0, 50.0)
        assert isinstance(cone, Polygon)
        assert cone.is_valid
        assert cone.area > 0
    
    def test_cone_contains_origin(self):
        """Cone contains origin point."""
        cone = downwind_cone_polygon(29.0, 77.0, 160.0, 50.0)
        origin = Point(77.0, 29.0)
        assert cone.contains(origin) or cone.touches(origin)
    
    def test_cone_length(self):
        """Cone extends approximately correct distance."""
        cone = downwind_cone_polygon(0, 0, 0, 100.0)  # North
        # Furthest point should be ~100 km away
        bounds = cone.bounds
        # Max distance from origin
        max_dist = max(
            haversine_km(0, 0, bounds[3], bounds[0]),
            haversine_km(0, 0, bounds[3], bounds[2]),
        )
        assert 90 <= max_dist <= 115


class TestClusterHull:
    """Test cluster hull generation."""
    
    def test_single_point(self):
        """Single point -> buffered polygon."""
        points = [(29.0, 77.0)]
        hull = cluster_hull(points)
        assert isinstance(hull, Polygon)
        assert hull.is_valid
        assert hull.area > 0
    
    def test_two_points(self):
        """Two points -> buffered linestring."""
        points = [(29.0, 77.0), (29.1, 77.1)]
        hull = cluster_hull(points)
        assert isinstance(hull, Polygon)
        assert hull.is_valid
        assert hull.area > 0
    
    def test_three_points(self):
        """Three points -> convex hull."""
        points = [(29.0, 77.0), (29.1, 77.0), (29.0, 77.1)]
        hull = cluster_hull(points)
        assert isinstance(hull, Polygon)
        assert hull.is_valid
        assert hull.area > 0
    
    def test_empty_list(self):
        """Empty list -> empty polygon."""
        hull = cluster_hull([])
        assert isinstance(hull, Polygon)
        assert hull.is_empty


class TestGeoJSONFeature:
    """Test GeoJSON feature conversion."""
    
    def test_point_feature(self):
        """Point converts to GeoJSON Feature."""
        pt = Point(77.0, 29.0)
        feature = to_geojson_feature(pt, {"name": "test"})
        assert feature["type"] == "Feature"
        assert feature["geometry"]["type"] == "Point"
        assert feature["geometry"]["coordinates"] == [77.0, 29.0]
        assert feature["properties"]["name"] == "test"
    
    def test_none_geometry(self):
        """None geometry returns null geometry."""
        feature = to_geojson_feature(None, {"name": "test"})
        assert feature["geometry"] is None
    
    def test_polygon_coordinates_order(self):
        """Polygon coordinates in [lon, lat] order."""
        poly = Polygon([(77, 29), (78, 29), (78, 30), (77, 30), (77, 29)])
        feature = to_geojson_feature(poly, {})
        coords = feature["geometry"]["coordinates"][0]
        # First coordinate should be [lon, lat]
        assert coords[0][0] == 77  # lon
        assert coords[0][1] == 29  # lat


class TestSanityChecks:
    """Sanity checks from the spec."""
    
    def test_wind_from_340_toward_160(self):
        """Wind from 340° (NNW) travels toward 160° (SSE)."""
        assert wind_toward_deg(340) == 160
    
    def test_station_sse_of_fire_aligned(self):
        """Station SSE of fire with wind from NNW -> aligned."""
        # Fire at 29.0, 77.0
        # Station at 28.7, 77.2 (SSE)
        bearing = initial_bearing_deg(29.0, 77.0, 28.7, 77.2)
        # Bearing should be ~155-165°
        assert 145 <= bearing <= 170
        
        wind_from = 340
        wind_toward = wind_toward_deg(wind_from)  # 160
        angle_diff = angular_difference_deg(bearing, wind_toward)
        # Should be small (< 30°)
        assert angle_diff <= 30
        
        alignment = classify_alignment(angle_diff, 14.0)
        assert alignment == WindAlignment.POTENTIALLY_ALIGNED
    
    def test_station_nnw_of_fire_not_aligned(self):
        """Station NNW of fire with wind from NNW -> NOT aligned (wind blows away)."""
        # Fire at 29.0, 77.0
        # Station at 29.3, 76.8 (NNW)
        bearing = initial_bearing_deg(29.0, 77.0, 29.3, 76.8)
        # Bearing should be ~340-350°
        assert 325 <= bearing <= 360 or bearing <= 10
        
        wind_from = 340
        wind_toward = wind_toward_deg(wind_from)  # 160
        angle_diff = angular_difference_deg(bearing, wind_toward)
        # Should be large (~180°)
        assert angle_diff >= 150
        
        alignment = classify_alignment(angle_diff, 14.0)
        assert alignment == WindAlignment.NOT_ALIGNED
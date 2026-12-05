"""Tests for API endpoints."""
from __future__ import annotations

import pytest
from httpx import AsyncClient
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    """Test client fixture."""
    return TestClient(app)


class TestHealthEndpoint:
    """Test /api/health endpoint."""
    
    def test_health_returns_200(self, client):
        response = client.get("/api/health")
        assert response.status_code == 200
    
    def test_health_response_structure(self, client):
        response = client.get("/api/health")
        data = response.json()
        
        assert "data" in data
        assert "meta" in data
        assert data["data"]["status"] == "ok"
        assert "version" in data["data"]
        assert "uptime_seconds" in data["data"]
        assert data["data"]["uptime_seconds"] >= 0
    
    def test_health_fast(self, client):
        """Health check should be fast (< 100ms)."""
        import time
        start = time.time()
        response = client.get("/api/health")
        elapsed = (time.time() - start) * 1000
        
        assert response.status_code == 200
        assert elapsed < 100, f"Health check took {elapsed:.1f}ms, expected < 100ms"


class TestSourcesStatusEndpoint:
    """Test /api/sources/status endpoint."""
    
    def test_sources_status_returns_200(self, client):
        response = client.get("/api/sources/status")
        assert response.status_code == 200
    
    def test_sources_status_structure(self, client):
        response = client.get("/api/sources/status")
        data = response.json()
        
        assert "data" in data
        assert "meta" in data
        assert "sources" in data["data"]
        assert "integration" in data["data"]


class TestDataEndpoints:
    """Test data endpoints: fires, clusters, stations, anomalies, weather."""
    
    def test_fires_endpoint(self, client):
        response = client.get("/api/fires?mode=demo")
        assert response.status_code == 200
        data = response.json()
        assert "data" in data
        assert "fires" in data["data"]
        assert isinstance(data["data"]["fires"], list)
    
    def test_clusters_endpoint(self, client):
        response = client.get("/api/clusters?mode=demo")
        assert response.status_code == 200
        data = response.json()
        assert "clusters" in data["data"]
    
    def test_stations_endpoint(self, client):
        response = client.get("/api/stations?mode=demo")
        assert response.status_code == 200
        data = response.json()
        assert "stations" in data["data"]
    
    def test_anomalies_endpoint(self, client):
        response = client.get("/api/anomalies?mode=demo")
        assert response.status_code == 200
        data = response.json()
        assert "anomalies" in data["data"]
    
    def test_weather_endpoint(self, client):
        response = client.get("/api/weather?lat=29.0&lon=77.0")
        assert response.status_code == 200
        data = response.json()
        assert "weather" in data["data"]


class TestIncidentsEndpoints:
    """Test incidents endpoints."""
    
    def test_incidents_endpoint(self, client):
        response = client.get("/api/incidents?mode=demo&scenario=aligned")
        assert response.status_code == 200
        data = response.json()
        
        assert "data" in data
        assert "incidents" in data["data"]
        assert "counts" in data["data"]
        assert isinstance(data["data"]["incidents"], list)
    
    def test_incidents_aligned_has_high(self, client):
        """Aligned scenario should have high priority incident."""
        response = client.get("/api/incidents?mode=demo&scenario=aligned")
        data = response.json()
        
        incidents = data["data"]["incidents"]
        high = [i for i in incidents if i["priority"] == "high"]
        assert len(high) > 0, "Aligned scenario should have high priority incident"
        
        # Check score breakdown
        for inc in high:
            assert "score_breakdown" in inc
            assert "priority_score" in inc
            assert inc["priority_score"] is not None
            total = sum(b["points"] for b in inc["score_breakdown"])
            assert abs(total - inc["priority_score"]) < 0.1
    
    def test_incidents_opposite_wind_no_high(self, client):
        """Opposite wind should not have high priority."""
        response = client.get("/api/incidents?mode=demo&scenario=opposite_wind")
        data = response.json()
        
        incidents = data["data"]["incidents"]
        high = [i for i in incidents if i["priority"] == "high"]
        assert len(high) == 0, "Opposite wind should not have high priority"
        
        # Check wind alignment is not_aligned
        for inc in incidents:
            if inc.get("wind_alignment") == "not_aligned":
                return
        assert False, "Expected at least one incident with not_aligned wind"
    
    def test_incidents_no_coverage_insufficient_data(self, client):
        """No coverage scenario should have insufficient_data."""
        response = client.get("/api/incidents?mode=demo&scenario=no_coverage")
        data = response.json()
        
        incidents = data["data"]["incidents"]
        insufficient = [i for i in incidents if i["priority"] == "insufficient_data"]
        assert len(insufficient) > 0, "No coverage should have insufficient_data"
        
        inc = insufficient[0]
        assert inc["priority_score"] is None
        assert inc["station"] is None
        assert any("coverage" in m.lower() for m in inc["missing_evidence"])
    
    def test_incident_by_id(self, client):
        """Get single incident by ID."""
        # First get list
        response = client.get("/api/incidents?mode=demo&scenario=aligned")
        data = response.json()
        incidents = data["data"]["incidents"]
        
        if incidents:
            incident_id = incidents[0]["incident_id"]
            response = client.get(f"/api/incidents/{incident_id}?mode=demo&scenario=aligned")
            assert response.status_code == 200
            data = response.json()
            assert data["data"]["incidents"][0]["incident_id"] == incident_id
    
    def test_incident_not_found_404(self, client):
        """Unknown incident ID returns 404."""
        response = client.get("/api/incidents/inc-nonexistent?mode=demo")
        assert response.status_code == 404
        data = response.json()
        assert "detail" in data
        assert "not found" in data["detail"].lower()
    
    def test_incidents_min_priority_filter(self, client):
        """Filter by min_priority works."""
        response = client.get("/api/incidents?mode=demo&scenario=aligned&min_priority=high")
        data = response.json()
        
        incidents = data["data"]["incidents"]
        for inc in incidents:
            assert inc["priority"] == "high"
    
    def test_incidents_limit(self, client):
        """Limit parameter works."""
        response = client.get("/api/incidents?mode=demo&scenario=aligned&limit=1")
        data = response.json()
        
        assert len(data["data"]["incidents"]) <= 1


class TestMapEndpoint:
    """Test /api/map endpoint."""
    
    def test_map_endpoint(self, client):
        response = client.get("/api/map?mode=demo")
        assert response.status_code == 200
        data = response.json()
        
        assert "data" in data
        assert "layers" in data["data"]
        
        layers = data["data"]["layers"]
        assert "fire_points" in layers
        assert "fire_clusters" in layers
        assert "stations" in layers
        assert "incident_links" in layers
        assert "downwind_cones" in layers
        
        # All should be FeatureCollections
        for layer_name, layer in layers.items():
            assert layer["type"] == "FeatureCollection"
            assert "features" in layer
    
    def map_layers_valid_geojson(self, client):
        """Map layers are valid GeoJSON with [lon, lat] order."""
        response = client.get("/api/map?mode=demo")
        data = response.json()
        
        layers = data["data"]["layers"]
        
        # Check fire points
        for feature in layers["fire_points"]["features"]:
            coords = feature["geometry"]["coordinates"]
            assert len(coords) == 2
            assert -180 <= coords[0] <= 180  # lon
            assert -90 <= coords[1] <= 90    # lat
        
        # Check stations
        for feature in layers["stations"]["features"]:
            coords = feature["geometry"]["coordinates"]
            assert len(coords) == 2
            assert -180 <= coords[0] <= 180
            assert -90 <= coords[1] <= 90
        
        # Check incident links (LineStrings)
        for feature in layers["incident_links"]["features"]:
            coords = feature["geometry"]["coordinates"]
            assert len(coords) == 2  # LineString with 2 points
            for coord in coords:
                assert -180 <= coord[0] <= 180
                assert -90 <= coord[1] <= 90
        
        # Check downwind cones (Polygons)
        for feature in layers["downwind_cones"]["features"]:
            coords = feature["geometry"]["coordinates"]
            assert len(coords) == 1  # One ring
            ring = coords[0]
            for coord in ring:
                assert -180 <= coord[0] <= 180
                assert -90 <= coord[1] <= 90


class TestSummaryEndpoint:
    """Test /api/summary endpoint."""
    
    def test_summary_endpoint(self, client):
        response = client.get("/api/summary?mode=demo&scenario=aligned")
        assert response.status_code == 200
        data = response.json()
        
        assert "data" in data
        assert "totals" in data["data"]
        assert "counts_by_priority" in data["data"]
        assert "last_updated" in data["data"]
        
        totals = data["data"]["totals"]
        assert "fires" in totals
        assert "clusters" in totals
        assert "stations" in totals
        assert "anomalies" in totals
        assert "incidents" in totals


class TestRefreshEndpoint:
    """Test /api/refresh endpoint."""
    
    def test_refresh_endpoint(self, client):
        response = client.post("/api/refresh")
        assert response.status_code == 200
        data = response.json()
        
        assert data["data"]["refreshed"] is True
        assert "cleared_entries" in data["data"]


class TestRootEndpoint:
    """Test root endpoint."""
    
    def test_root_endpoint(self, client):
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        
        assert data["name"] == "SmokeTrace AI Backend"
        assert "docs" in data
        assert data["docs"] == "/docs"


class TestEnvelopeStructure:
    """Test all endpoints return envelope with data and meta."""
    
    endpoints = [
        "/api/health",
        "/api/sources/status",
        "/api/fires?mode=demo",
        "/api/clusters?mode=demo",
        "/api/stations?mode=demo",
        "/api/anomalies?mode=demo",
        "/api/weather?lat=29.0&lon=77.0",
        "/api/incidents?mode=demo&scenario=aligned",
        "/api/map?mode=demo",
        "/api/summary?mode=demo&scenario=aligned",
    ]
    
    @pytest.mark.parametrize("endpoint", endpoints)
    def test_envelope_structure(self, client, endpoint):
        response = client.get(endpoint)
        assert response.status_code == 200
        data = response.json()
        
        assert "data" in data, f"{endpoint}: missing 'data' in envelope"
        assert "meta" in data, f"{endpoint}: missing 'meta' in envelope"
        
        meta = data["meta"]
        assert "generated_at" in meta
        assert "data_mode" in meta
        assert "sources" in meta
        assert "integration" in meta
        assert "warnings" in meta
        assert "disclaimer" in meta
        assert meta["disclaimer"] == "Investigation-support only. Potential relationships are not proof of causation."


class TestCausationConfirmed:
    """Test causation_confirmed is always false."""
    
    def test_all_incidents_causation_false(self, client):
        response = client.get("/api/incidents?mode=demo&scenario=aligned")
        data = response.json()
        
        for inc in data["data"]["incidents"]:
            assert inc["causation_confirmed"] is False, f"Incident {inc['incident_id']} has causation_confirmed=True"


class TestBannedPhrases:
    """Test no banned phrases in API responses."""
    
    banned_phrases = [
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
    
    def test_incidents_no_banned_phrases(self, client):
        response = client.get("/api/incidents?mode=demo&scenario=aligned")
        data = response.json()
        
        for inc in data["data"]["incidents"]:
            for field in ["explanation", "missing_evidence", "recommendation"]:
                if field in inc and inc[field]:
                    if isinstance(inc[field], list):
                        for item in inc[field]:
                            self._check_text(item)
                    else:
                        self._check_text(inc[field])
    
    def _check_text(self, text: str):
        text_lower = text.lower()
        for phrase in self.banned_phrases:
            assert phrase.lower() not in text_lower, f"Banned phrase '{phrase}' found in: {text}"


class TestDataModeAutoFallback:
    """Test auto mode falls back to demo when live fails."""
    
    def test_auto_mode_fallback(self, client):
        # This test would need to mock the registry to simulate failures
        # For now, just verify the endpoint works in auto mode
        response = client.get("/api/incidents?mode=auto&scenario=aligned")
        assert response.status_code == 200
        data = response.json()
        
        # In demo environment, auto will likely use demo_fallback
        assert data["meta"]["data_mode"] in ["demo", "demo_fallback", "live"]


# Run with pytest -q
if __name__ == "__main__":
    pytest.main([__file__, "-v"])
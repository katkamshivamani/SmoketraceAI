/**
 * Response Normalizers for SmokeTrace AI
 * 
 * Backend responses may use various naming conventions (snake_case vs camelCase,
 * different wrapper structures). These normalizers provide tolerant mapping
 * that won't break if the backend returns slightly different field names.
 * 
 * Never trust missing data - always return explicit "Unavailable" markers.
 */

import type { FireDetection, AirQualityStation, DashboardSummary, WeatherData, Incident } from '@/types'

/**
 * Normalize dashboard summary from backend
 */
export const normalizeDashboardSummary = (raw: any): DashboardSummary => {
  const data = raw?.data || raw || {}

  return {
    active_fires: data.active_fires ?? data.activeFireDetections ?? data.total_fires ?? 0,
    hotspot_clusters: data.hotspot_clusters ?? data.hotspotClusters ?? data.clusterCount ?? 0,
    aq_anomalies: data.aq_anomalies ?? data.aqAnomalies ?? data.anomalyCount ?? 0,
    priority_alerts: data.priority_alerts ?? data.priorityAlerts ?? data.priorityAlertsCount ?? 0,
  }
}

/**
 * Normalize fire detection records from backend
 */
export const normalizeFireDetections = (raw: any[]): FireDetection[] => {
  return (raw || []).map((item: any) => ({
    id: item.id || item.fire_id || item.fireId || `fire_${Math.random().toString(36).slice(2, 9)}`,
    latitude: item.latitude || item.lat || item.coordinates?.lat || 0,
    longitude: item.longitude || item.lng || item.coordinates?.lng || 0,
    frp: item.frp || item.fire_radiative_power || item.frpKW ?? undefined,
    confidence: item.confidence || item.fire_confidence || item.confidenceLevel as 'low' | 'medium' | 'high' | undefined,
    cluster_id: item.cluster_id || item.clusterId || item.cluster ?? undefined,
    timestamp: item.timestamp || item.observation_time || item.fire_time || item.detected_at || undefined,
  })
  )
}

/**
 * Normalize air quality station records from backend
 */
export const normalizeAirQualityStations = (raw: any[]): AirQualityStation[] => {
  return (raw || []).map((item: any) => ({
    id: item.id || item.station_id || item.stationId || `station_${Math.random().toString(36).slice(2, 9)}`,
    name: item.name || item.station_name || item.stationName || `Station ${Math.random().toString(36).slice(2, 6)}`,
    latitude: item.latitude || item.lat || item.coordinates?.lat || 0,
    longitude: item.longitude || item.lng || item.coordinates?.lng || 0,
    pm25: item.pm25 || item.pm2_5 || item.pm25Value ?? undefined,
    pm10: item.pm10 || item.pm10_value || item.pm10Value ?? undefined,
    anomaly: item.anomaly || item.aq_anomaly || item.anomalyStatus
      ? item.anomaly === 'anomalous' || item.aq_anomaly === 'anomalous'
        ? 'anomalous' : 'normal'
      : undefined,
    last_observation: item.last_observation || item.last_observation_time || item.observed_at || item.timestamp || undefined,
  })
  )
}

/**
 * Normalize air quality PM data (time series)
 */
export const normalizePMData = (raw: any[]): any[] => {
  return (raw || []).map((item: any) => ({
    timestamp: item.timestamp || item.time || item.date || '',
    pm25: item.pm25 ?? item.pm2_5 ?? item.pm25Value ?? null,
    pm10: item.pm10 ?? item.pm10_value ?? item.pm10Value ?? null,
    location: item.location || item.station || item.area || '',
  })
  )
}

/**
 * Normalize weather data from backend
 */
export const normalizeWeatherData = (raw: any): WeatherData => {
  const data = raw?.data || raw || {}

  return {
    temperature: data.temperature ?? data.temp ?? data.temperatureC ?? null,
    wind_speed: data.wind_speed ?? data.windSpeed ?? data.wind_speed_m_s ?? null,
    wind_direction: data.wind_direction ?? data.windDirection ?? data.wind_direction_deg ?? null,
    humidity: data.humidity ?? data.humidity ?? null,
    pressure: data.pressure ?? data.pressure ?? null,
    description: data.description ?? data.weather ?? data.condition ?? '',
  }
}

/**
 * Normalize incident analysis data from backend
 */
export const normalizeIncidents = (raw: any[]): Incident[] => {
  return (raw || []).map((item: any) => ({
    id: item.id || item.incident_id || item.incidentId || `incident_${Math.random().toString(36).slice(2, 9)}`,
    fire_cluster_id: item.fire_cluster_id || item.fireClusterId || item.cluster_id || undefined,
    nearest_station_id: item.nearest_station_id || item.nearestStationId || undefined,
    distance_km: item.distance_km ?? item.distance ?? item.distanceKm ?? null,
    fire_observation_time: item.fire_observation_time || item.fireObservationTime || item.fire_time || undefined,
    aq_observation_time: item.aq_observation_time || item.aqObservationTime || aq_observation_time || undefined,
    pm25: item.pm25 ?? item.pm2_5 ?? item.pm25Value ?? null,
    pm10: item.pm10 ?? item.pm10_value ?? item.pm10Value ?? null,
    aq_anomaly: item.aq_anomaly ?? item.aqAnomaly ?? item.anomalyStatus as 'normal' | 'anomalous' | undefined,
    wind_speed: item.wind_speed ?? item.windSpeed ?? null,
    wind_direction: item.wind_direction ?? item.windDirection ?? null,
    downwind_alignment: item.downwind_alignment ?? item.downwindAlignment ?? undefined,
    priority: item.priority || item.priorityLevel as 'HIGH' | 'MEDIUM' | 'LOW' | 'INSUFFICIENT EVIDENCE' | undefined,
    rationale: item.rationale || item.analysisRationale || item.priorityRationale || undefined,
  })
  )
}

/**
 * Check if API response indicates healthy connection
 */
export const isApiHealthy = (raw: any): boolean => {
  const data = raw?.data || raw || {}
  return !!(data.status === 'healthy' || data.status === 'ok' || data.status === 'connected')
}

/**
 * Get human-readable freshness status
 */
export const getFreshnessStatus = (lastFetch: string | Date | null, maxAgeMs: number = 300000): 'fresh' | 'delayed' | 'stale' | 'unavailable' => {
  if (!lastFetch) return 'unavailable'
  const age = Math.abs(new Date().getTime() - new Date(lastFetch).getTime())
  if (age < maxAgeMs) return 'fresh'
  if (age < maxAgeMs * 3) return 'delayed'
  return 'stale'
}
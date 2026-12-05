import apiClient from '../api/client'
import type { Incident } from '@/types'
import { endpoints, normalizeIncidents } from '../api/endpoints'
import type { AxiosError } from 'axios'

export interface IncidentsApiResult {
  incidents: Incident[]
  error: string | null
  healthy: boolean
}

/**
 * Fetch incident analysis data from backend
 * 
 * Incidents are pre-computed analyses combining:
 * - Fire cluster locations
 - Nearest air quality stations
 * - Distance calculations
 * - Wind alignment analysis
 * - Priority ratings
 */
export const fetchIncidents = async (): Promise<IncidentsApiResult> => {
  try {
    const response = await apiClient.get(endpoints.incidents)
    const incidents = normalizeIncidents(response.data)

    return {
      incidents,
      error: null,
      healthy: true,
    }
  } catch (error) {
    const axiosError = error as AxiosError
    console.error('Incidents API error:', axiosError.message)
    return {
      incidents: [],
      error: axiosError.message || 'Failed to fetch incident data',
      healthy: false,
    }
  }
}

/**
 * Fetch a specific incident by ID
 * @param incidentId The incident ID
 */
export const fetchIncidentById = async (incidentId: string | number): Promise<{
  incident: Incident | null
  error: string | null
  healthy: boolean
}> => {
  try {
    const response = await apiClient.get(`${endpoints.incidents}/${incidentId}`)
    const incident = {
      id: response.data.id || response.data.incidentId || incidentId,
      fire_cluster_id: response.data.fire_cluster_id || response.data.fireClusterId,
      nearest_station_id: response.data.nearest_station_id || response.data.nearestStationId,
      distance_km: response.data.distance_km || response.data.distanceKm || null,
      fire_observation_time: response.data.fire_observation_time || response.data.fireObservationTime,
      aq_observation_time: response.data.aq_observation_time || response.data.aqObservationTime,
      pm25: response.data.pm25 ?? response.data.pm2_5 ?? null,
      pm10: response.data.pm10 ?? response.data.pm10_value ?? null,
      aq_anomaly: response.data.aq_anomaly ?? response.data.aqAnomaly as
        | 'normal'
        | 'anomalous'
        | undefined,
      wind_speed: response.data.wind_speed ?? response.data.windSpeed ?? null,
      wind_direction: response.data.wind_direction ?? response.data.windDirection ?? null,
      downwind_alignment: response.data.downwind_alignment ?? response.data.downwindAlignment,
      priority: response.data.priority || response.data.priorityLevel
        as 'HIGH' | 'MEDIUM' | 'LOW' | 'INSUFFICIENT EVIDENCE' | undefined,
      rationale: response.data.rationale || response.data.analysisRationale,
    }

    return {
      incident,
      error: null,
      healthy: true,
    }
  } catch (error) {
    const axiosError = error as AxiosError
    console.error('Fetch incident by ID error:', axiosError.message)
    return {
      incident: null,
      error: axiosError.message || 'Failed to fetch incident details',
      healthy: false,
    }
  }
}
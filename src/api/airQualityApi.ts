import apiClient from '../api/client'
import type { AirQualityStation } from '@/types'
import { endpoints, normalizeAirQualityStations, normalizePMData } from '../api/endpoints'
import type { AxiosError } from 'axios'

export interface AirQualityApiResult {
  stations: AirQualityStation[]
  pmHistory: any[]
  errors: string[]
  healthy: boolean
}

/**
 * Fetch air quality monitoring stations from backend
 */
export const fetchAirQualityStations = async (): Promise<AirQualityApiResult> => {
  try {
    const response = await apiClient.get(endpoints.airQualityStations)
    const stations = normalizeAirQualityStations(response.data)
    const pmHistory = normalizePMData(response.data.pm_history || response.data.pm25_history || [])

    return {
      stations,
      pmHistory,
      errors: [],
      healthy: true,
    }
  } catch (error) {
    const axiosError = error as AxiosError
    console.error('Air quality stations API error:', axiosError.message)
    return {
      stations: [],
      pmHistory: [],
      errors: [axiosError.message || 'Failed to fetch air quality stations'],
      healthy: false,
    }
  }
}

/**
 * Fetch air quality anomaly stations from backend
 */
export const fetchAirQualityAnomalies = async (): Promise<{
  anomalousStations: AirQualityStation[]
  error: string | null
  healthy: boolean
}> => {
  try {
    const response = await apiClient.get(endpoints.airQualityAnomalies)
    const stations = normalizeAirQualityStations(response.data.anomalous || response.data || [])
    return {
      anomalousStations: stations,
      error: null,
      healthy: true,
    }
  } catch (error) {
    const axiosError = error as AxiosError
    console.error('Air quality anomalies API error:', axiosError.message)
    return {
      anomalousStations: [],
      error: axiosError.message || 'Failed to fetch AQ anomalies',
      healthy: false,
    }
  }
}

/**
 * Fetch PM2.5/PM10 time series data for a specific station
 */
export const fetchStationPMHistory = async (stationId: string | number): Promise<{
  history: any[]
  error: string | null
  healthy: boolean
}> => {
  try {
    const response = await apiClient.get(`${endpoints.airQualityPM}?station_id=${stationId}`)
    const history = normalizePMData(response.data)
    return {
      history,
      error: null,
      healthy: true,
    }
  } catch (error) {
    const axiosError = error as AxiosError
    console.error('Station PM history API error:', axiosError.message)
    return {
      history: [],
      error: axiosError.message || 'Failed to fetch station PM history',
      healthy: false,
    }
  }
}
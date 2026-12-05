import apiClient from '../api/client'
import type { AxiosError } from 'axios'
import { endpoints } from '../api/endpoints'

export interface HealthCheckResult {
  healthy: boolean
  timestamp: string | null
  services: Record<string, boolean>
  error: string | null
}

/**
 * Check backend API health status
 * 
 * Useful for UI connection status indicators
 * and graceful degradation when services are down.
 */
export const checkHealth = async (): Promise<HealthCheckResult> => {
  try {
    const response = await apiClient.get(endpoints.health)
    const data = response.data.data || response.data || {}

    const services: Record<string, boolean> = {}
    if (data.services) {
      Object.keys(data.services).forEach((key: string) => {
        services[key] = !!data.services[key]
      })
    }

    return {
      healthy: data.healthy === true || data.status === 'healthy' || data.status === 'ok',
      timestamp: data.timestamp || new Date().toISOString(),
      services,
      error: null,
    }
  } catch (error) {
    const axiosError = error as AxiosError
    console.error('Health check API error:', axiosError.message)
    return {
      healthy: false,
      timestamp: null,
      services: {},
      error: axiosError.message || 'Unable to reach backend services',
    }
  }
}

export default { checkHealth }
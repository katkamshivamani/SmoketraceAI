import apiClient from '../api/client'
import type { DashboardSummary } from '@/types'
import { endpoints, normalizeDashboardSummary, isApiHealthy, getFreshnessStatus } from '../api/endpoints'
import type { AxiosError } from 'axios'

export interface DashboardApiResult {
  summary: DashboardSummary | null
  error: string | null
  lastFetch: string | null
  healthy: boolean
}

/**
 * Fetch dashboard summary from backend
 */
export const fetchDashboardSummary = async (): Promise<DashboardApiResult> => {
  try {
    const response = await apiClient.get(endpoints.dashboardSummary)
    const normalized = normalizeDashboardSummary(response.data)
    const healthy = isApiHealthy(response.data)
    const freshness = getFreshnessStatus(response.headers['x-api-fetch-time'])

    return {
      summary: normalized,
      error: null,
      lastFetch: freshness,
      healthy,
    }
  } catch (error) {
    const axiosError = error as AxiosError
    console.error('Dashboard API error:', axiosError.message)
    return {
      summary: null,
      error: axiosError.message || 'Failed to fetch dashboard summary',
      lastFetch: null,
      healthy: false,
    }
  }
}

export default { fetchDashboardSummary }
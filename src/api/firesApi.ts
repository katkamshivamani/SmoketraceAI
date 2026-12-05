import apiClient from '../api/client'
import type { FireDetection } from '@/types'
import { endpoints, normalizeFireDetections } from '../api/endpoints'
import type { AxiosError } from 'axios'

export interface FiresApiResult {
  detections: FireDetection[]
  error: string | null
  healthy: boolean
}

/**
 * Fetch fire detections from backend with optional filters
 * 
 * Available query parameters:
 * -?confidence=low|medium|high
 * -?cluster_id=<id>
 * -?bbox=north,south,east,west
 */
export const fetchFireDetections = async (params?: Record<string, string | number>): Promise<FiresApiResult> => {
  try {
    const url = endpoints.fires + (params ? `?${new URLSearchParams(params).toString()}` : '')
    const response = await apiClient.get(url)
    const normalized = normalizeFireDetections(response.data)
    return {
      detections: normalized,
      error: null,
      healthy: true,
    }
  } catch (error) {
    const axiosError = error as AxiosError
    console.error('Fires API error:', axiosError.message)
    return {
      detections: [],
      error: axiosError.message || 'Failed to fetch fire detections',
      healthy: false,
    }
  }
}

/**
 * Fetch fire cluster analysis from backend
 */
export const fetchFireClusters = async (): Promise<{ clusters: any[]; error: string | null; healthy: boolean }> => {
  try {
    const response = await apiClient.get(endpoints.firesClusters)
    return {
      clusters: response.data.data || response.data.clusters || response.data || [],
      error: null,
      healthy: true,
    }
  } catch (error) {
    const axiosError = error as AxiosError
    console.error('Fire clusters API error:', axiosError.message)
    return {
      clusters: [],
      error: axiosError.message || 'Failed to fetch fire clusters',
      healthy: false,
    }
  }
}

/**
 * Fire detection trend data (time series)
 */
export const fetchFireTrend = async (): Promise<{ timestamps: string[]; counts: number[]; error: string | null; healthy: boolean }> => {
  try {
    const response = await apiClient.get(endpoints.fireTrend)
    const data = response.data.data || response.data || []
    const timestamps = data.map((item: any) => item.timestamp || item.time || '')
    const counts = data.map((item: any) => item.count || item.detections || 0)
    return {
      timestamps,
      counts,
      error: null,
      healthy: true,
    }
  } catch (error) {
    const axiosError = error as AxiosError
    console.error('Fire trend API error:', axiosError.message)
    return {
      timestamps: [],
      counts: [],
      error: axiosError.message || 'Failed to fetch fire trend data',
      healthy: false,
    }
  }
}
/**
 * API Endpoint Constants for SmokeTrace AI
 * 
 * Proposed backend endpoints:
 * 
 * GET    /api/dashboard/summary     - Dashboard KPI summary
 * GET    /api/fires                 - List fire detections with filters
 * GET    /api/fires/clusters        - Fire cluster analysis
 * GET    /api/air-quality/stations  - Air quality monitoring stations
 * GET    /api/air-quality/anomalies - AQ anomaly stations
 * GET    /api/weather               - Current weather data
 * GET    /api/incidents             - Incident analysis data
 * GET    /api/health                - Health check
 * 
 * This file centralizes all endpoint URLs so they can be
 * easily modified if the backend team uses different routes.
 */

export const endpoints = {
  // Dashboard
  dashboardSummary: '/api/dashboard/summary',

  // Fire detection endpoints
  fires: '/api/fires',
  firesClusters: '/api/fires/clusters',
  fireTrend: '/api/fires/trend',

  // Air quality endpoints
  airQualityStations: '/api/air-quality/stations',
  airQualityAnomalies: '/api/air-quality/anomalies',
  airQualityPM: '/api/air-quality/pm',

  // Weather endpoints
  weather: '/api/weather',

  // Incident endpoints
  incidents: '/api/incidents',
  health: '/api/health',
} as const

export type EndpointKey = keyof typeof endpoints

// Helper to get full URL with optional path parameters
export const buildUrl = (endpoint: string, params?: Record<string, string | number>): string => {
  let url = endpoint
  if (params) {
    const searchParams = new URLSearchParams()
    Object.entries(params).forEach(([key, value]) => {
      searchParams.append(key, String(value))
    })
    url += `?${searchParams.toString()}`
  }
  return url
}
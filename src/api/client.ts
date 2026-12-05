import axios, { AxiosInstance, AxiosError } from 'axios'

/**
 * Axios API client for SmokeTrace AI frontend.
 * 
 * Base URL is read from environment variable VITE_API_BASE_URL.
 * Falls back to relative paths for demo mode.
 * 
 * All endpoints are defined in src/api/endpoints.ts for easy maintenance.
 */

const baseURL = import.meta.env.VITE_API_BASE_URL || '/api'

export const apiClient: AxiosInstance = axios.create({
  baseURL,
  timeout: 15000,
  headers: {
    'Content-Type': 'application/json',
    'Accept': 'application/json',
  },
})

// Request interceptor - add auth token if available
apiClient.interceptors.request.use(
  (config) => {
    const token = typeof window !== 'undefined' ? localStorage.getItem('smoketrace_token') : null
    if (token) {
      config.headers.Authorization = `Bearer ${token}`
    }
    return config
  },
  (error) => Promise.reject(error)
)

// Response interceptor - handle common errors and normalize response data
apiClient.interceptors.response.use(
  (response) => {
    // Standardize response format: expect { data, status, message }
    if (response.data && typeof response.data === 'object' && !('data' in response.data)) {
      // If response is already an object without a 'data' wrapper, wrap it
      const originalData = response.data
      response.data = { data: originalData, status: response.status, message: response.statusText }
    }
    return response
  },
  (error: AxiosError) => {
    // Handle specific error cases
    if (error.code === 'ECONNABORTED') {
      error.message = 'Request timed out. Please check your connection and try again.'
    }
    if (error.response?.status === 401) {
      // Unauthorized - could trigger logout here
      console.warn('Unauthorized API access')
    }
    if (error.response?.status === 500) {
      error.message = 'Server error. Please try again later.'
    }
    return Promise.reject(error)
  }
)

export default apiClient
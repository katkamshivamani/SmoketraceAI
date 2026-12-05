import apiClient from '../api/client'
import type { WeatherData } from '@/types'
import { endpoints, normalizeWeatherData } from '../api/endpoints'
import type { AxiosError } from 'axios'

export interface WeatherApiResult {
  weather: WeatherData | null
  error: string | null
  healthy: boolean
}

/**
 * Fetch current weather data from Open-Meteo backend
 * 
 * Open-Meteo provides free weather data without requiring an API key.
 * Endpoint: /api/weather - returns current conditions for India region.
 */
export const fetchWeather = async (): Promise<WeatherApiResult> => {
  try {
    // Open-Meteo typically uses specific coordinates; we'll use India center
    // or allow coordinates as params. For now, fetch general India region.
    const response = await apiClient.get(endpoints.weather)
    const weather = normalizeWeatherData(response.data)

    return {
      weather,
      error: null,
      healthy: true,
    }
  } catch (error) {
    const axiosError = error as AxiosError
    console.error('Weather API error:', axiosError.message)
    // Open-Meteo may be unavailable; return null gracefully
    return {
      weather: null,
      error: axiosError.message || 'Weather data temporarily unavailable',
      healthy: false,
    }
  }
}

/**
 * Fetch weather for specific coordinates
 * @param lat Latitude
 * @param lng Longitude
 */
export const fetchWeatherForCoords = async (lat: number, lng: number): Promise<WeatherApiResult> => {
  try {
    const response = await apiClient.get(endpoints.weather, {
      params: { lat: lat.toString(), lng: lng.toString() },
    })
    const weather = normalizeWeatherData(response.data)

    return {
      weather,
      error: null,
      healthy: true,
    }
  } catch (error) {
    const axiosError = error as AxiosError
    console.error('Weather coords API error:', axiosError.message)
    return {
      weather: null,
      error: axiosError.message || 'Weather data temporarily unavailable',
      healthy: false,
    }
  }
}
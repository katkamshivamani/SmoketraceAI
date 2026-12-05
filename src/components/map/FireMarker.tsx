import React from 'react'

/**
 * FireMarker - Custom marker component for fire detections on the India map
 * Uses orange color scheme consistent with the app's visual language
 */
export const FireMarker: React.FC<{
  latitude: number
  longitude: number
  frp?: number
  confidence?: 'low' | 'medium' | 'high'
  cluster_id?: string
  timestamp?: string
}> = ({
  latitude,
  longitude,
  frp,
  confidence,
  cluster_id,
  timestamp,
}) => {
  const confidenceLabel = confidence
    ? `${confidence.charAt(0).toUpperCase() + confidence.slice(1)} confidence`
    : 'Confidence unknown'

  return {
    // This component is used within IndiaMap's Marker elements
    // and receives props from the map rendering
  }
}
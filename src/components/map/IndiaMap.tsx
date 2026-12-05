import React, { useEffect, useRef } from 'react'
import { MapContainer, TileLayer, Marker, Circle, Popup, useMapEvents, GeoJSON } from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import { useMap } from 'react-leafl'
import type { Map } from 'leaflet'

// India center coordinates
const INDIA_CENTER = { lat: 20.5937, lng: 78.9629 }
const INDIA_BOUNDS = [
  [35.5, 68.0], // NW
  [6.5, 97.5],  // SE
]

interface FireDetection {
  id: string
  latitude: number
  longitude: number
  frp?: number
  confidence?: 'low' | 'medium' | 'high'
  cluster_id?: string
  timestamp?: string
}

interface AirQualityStation {
  id: string
  name: string
  latitude: number
  longitude: number
  pm25?: number
  pm10?: number
  anomaly?: 'normal' | 'anomalous' | 'unavailable'
  last_observation?: string
}

interface WindData {
  latitude: number
  longitude: number
  direction: number // degrees from north
  speed: number
}

export const IndiaMap: React.FC = ({
  fireDetections = [],
  airQualityStations = [],
  windData = [],
}: {
  fireDetections: FireDetection[]
  airQualityStations: AirQualityStation[]
  windData: WindData[]
}) => {
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const loadLeafletCSS = () => {
      const link = document.createElement('link')
      link.rel = 'stylesheet'
      link.href = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css'
      link.integrity =
        'sha256-p4N8zosnZKMocGZXKZfXW5/7G0rbs04eD4dJIEx/ExS6bHF8='
      document.head.appendChild(link)
    }
    loadLeafletCSS()
    setIsLoading(false)
  }, [])

  if (isLoading) {
    return (
      <div className="h-96 flex items-center justify-center text-muted">
        <span>Loading map...</span>
      </div>
    )
  }

  if (error) {
    return (
      <div className="h-96 border border-border rounded bg-card text-center p-6">
        <p className="text-sm">{error}</p>
        <button
          onClick={() => window.location.reload()}
          className="mt-3 btn btn-orange"
        >
          Retry
        </button>
      </div>
    )
  }

  return (
    <div className="h-[500px] w-full rounded-lg overflow-hidden bg-card border border-border">
      <MapContainer
        center={INDIA_CENTER}
        zoom={4}
        className="w-full h-full"
        whenCreated={(map: Map) => {
          // Fit bounds to India
          map.fitBounds(INDIA_BOUNDS)
          // Add zoom control
          map.addControl(map.zoomControl.setPosition('topright'))
        }}
      >
        {/* OSM Standard Tile Layer */}
        <TileLayer
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          maxZoom={19}
        />

        {/* Fire Detection Markers */}
        {fireDetections.map((fire) => (
          <Marker
            key={fire.id}
            position={[fire.latitude, fire.longitude]}
            className="custom-fire-marker"
            riseOnHover
          >
            <Popup>
              <div className="popup-content">
                <h4 className="font-bold text-orange">
                  Fire Detection {fire.confidence?.charAt(0).toUpperCase() + fire.confidence?.slice() || '—'}
                </h4>
                <p className="text-muted/60 text-xs">
                  {fire.timestamp || 'No timestamp'}
                </p>
                {fire.frp !== undefined && (
                  <p className="text-sm">
                    <strong>FRP:</strong> {fire.frp} MW
                  </p>
                )}
                {fire.cluster_id && (
                  <p className="text-sm mt-1">
                    <strong>Cluster:</strong> {fire.cluster_id}
                  </p>
                )}
              </div>
            </Popup>
          </Marker>
        ))}

        {/* Fire Clusters as Circle Overlays */}
        {fireDetections
          .filter((f) => f.cluster_id)
          .reduce((acc: Record<string, FireDetection[]>, fire) => {
            const key = fire.cluster_id
            if (!acc[key]) acc[key] = []
            acc[key].push(fire)
            return acc
          }, {})
          .map((clusterFires, clusterId) => (
            <Circle
              key={clusterId}
              center={clusterFires[0]?.latitude ? [clusterFires[0].latitude, clusterFires[0].longitude] : INDIA_CENTER}
              radius={Math.max(80, clusterFires.length * 40)}
              color="orange"
              fillColor="orange"
              fillOpacity={0.3}
              stroke={true}
              className="cursor-pointer"
              >
              <Popup>
                <div className="popup-content">
                  <h4 className="font-bold text-orange">Fire Cluster {clusterId}</h4>
                  <p className="text-muted/60 text-xs">
                    {clusterFires.length} detections
                  </p>
                </div>
              </Popup>
            </Circle>
          ))}

        {/* Air Quality Stations */}
        {airQualityStations.map((station) => (
          <Marker
            key={station.id}
            position={[station.latitude, station.longitude]}
            className={`custom-aq-marker ${station.anomaly === 'anomalous' ? 'anomalous' : ''}`}
            riseOnHover
          >
            <Popup>
              <div className="popup-content">
                <h4 className="font-bold text-cyan">
                  {station.name}
                </h4>
                <p className="text-muted/60 text-xs">
                  PM2.5: {station.pm25 ?? 'N/A'} μg/m³
                </p>
                <p className="text-muted/60 text-xs">
                  PM10: {station.pm10 ?? 'N/A'} μg/m³
                </p>
                {station.last_observation && (
                  <p className="text-sm mt-1">
                    <strong>Observed:</strong> {new Date(
                      station.last_observation
                    ).toLocaleString()}
                  </p>
                )}
              </div>
            </Popup>
          </Marker>
        ))}

        {/* Wind Direction Indicators */}
        {windData.map((wind) => (
          <Marker
            key={wind.id}
            position={[wind.latitude, wind.longitude]}
            riseOnHover
          >
            <Popup>
              <div className="popup-content">
                <h4 className="font-bold text-cyan">Wind</h4>
                <p className="text-muted/60 text-xs">
                  Direction: {wind.direction}° FROM
                </p>
                <p className="text-sm mt-1">
                  <strong>Speed:</strong> {wind.speed} m/s
                </p>
              </div>
            </Popup>
            <div
              className="wind-indicator"
              style={{
                transform: `rotate(${wind.direction - 90}deg)`,
              }}
            />
          </Marker>
        ))}

        {/* Map Legend */}
        <div
          className="fixed top-6 left-6 bg-card border border-border rounded px-4 py-3 z-30"
        >
          <h5 className="text-sm font-semibold mb-3">Legend</h5>
          <div className="space-y-1 text-xs">
            <div className="flex items-center gap-2">
              <svg className="w-3 h-3" viewBox="0 0 24 24">
                <path
                  d="M12 7v6l4 2-4 2v6h-8v-6l-4-2 4-2v-6h8zm0-4v2h8v-2H12zm0-4v2h4v-2H12z"
                  fill="orange"
                />
              </svg>
              <span>Fire Detection</span>
            </div>
            <div className="flex items-center gap-2">
              <svg className="w-3 h-3" viewBox="0 0 24 24">
                <circle cx="12" cy="12" r="8" fill="orange" fillOpacity="0.3" stroke="orange" />
                <path
                  d="M12 4v7l1 2h-2l-1-2h-2l-1 2h-2l-1-2H5"
                  fill="none"
                  stroke="orange"
                  strokeWidth="2"
                />
              </svg>
              <span>Fire Cluster ({clusterFires.length} detections)</span>
            </div>
            <div className="flex items-center gap-2">
              <svg className="w-3 h-3" viewBox="0 0 24 24">
                <path
                  d="M12 7v6l4 2-4 2v6h-8v-6l-4-2 4-2v-6h8zm0-4v2h8v-2H12zm0-4v2h4v-2H12z"
                  fill="cyan"
                />
              </svg>
              <span>Air Quality Station</span>
            </div>
            <div className="flex items-center gap-2">
              <svg className="w-3 h-3" viewBox="0 0 24 24">
                <path
                  d="M12 7v6l4 2-4 2v6h-8v-6l-4-2 4-2v-6h8zm0-4v2h8v-2H12zm0-4v2h4v-2H12z"
                  fill="red"
                />
              </svg>
              <span>AQ Anomaly</span>
            </div>
            <div className="flex items-center gap-2">
              <svg className="w-3 h-3" viewBox="0 0 24 24">
                <path
                  d="M12 3L2 12h3v9L12 21L20 12L13 3H12z"
                  fill="green"
                />
              </svg>
              <span>Normal Conditions</span>
            </div>
          </div>
        </div>
      </MapContainer>
    </div>
  )
}
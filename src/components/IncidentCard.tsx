import React from 'react'

/**
 * IncidentCard - Master-detail incident investigation card
 * Shows fire cluster, nearest station, distance, times, readings, wind, and priority
 * Includes disclaimer about correlation vs causation
 */
export const IncidentCard: React.FC<{
  incident: any
  onPriorityChange?: (priority: string) => void
}> = ({ incident, onPriorityChange }) => {
  const priority = incident.priority || 'INSUFFICIENT EVIDENCE'
  const rationale = incident.rationale || 'Priority determined by backend analysis'

  const priorityColors = {
    HIGH: 'red-500',
    MEDIUM: 'orange-500',
    LOW: 'green-500',
    'INSUFFICIENT EVIDENCE': 'muted',
  }

  const priorityLabels = {
    HIGH: 'HIGH',
    MEDIUM: 'MEDIUM',
    LOW: 'LOW',
    'INSUFFICIENT EVIDENCE': 'Insufficient Evidence',
  }

  return (
    <div className="bg-card border border-border rounded p-6 mb-6">
      <h3 className="text-sm font-semibold uppercase tracking-wider mb-4 flex items-center gap-2">
        <svg className="w-4 h-4" viewBox="0 0 24 24">
          <path
            d="M12 7v6l4 2-4 2v6h-8v-6l-4-2 4-2v-6h8zm0-4v2h8v-2H12zm0-4v2h4v-2H12z"
            fill={priorityColors[priority as keyof typeof priorityColors]}
          />
        </svg>
        <span className={`text-white font-medium text-xs rounded px-2 py-0.5 ${priorityColors[priority as keyof typeof priorityColors]}`}>
          {priorityLabels[priority as keyof typeof priorityLabels]}
        </span>
      </h3>

      {/* Evidence chain summary */}
      <div className="space-y-4">
        {/* Fire Cluster & Station */}
        <div>
          <h4 className="text-xs font-medium uppercase tracking-wider text-orange mb-2">Fire Hotspot Cluster</h4>
          <p className="text-sm">{incident.fire_cluster_id || '—'}</p>
          <p className="text-xs text-muted/60">Cluster identification from DBSCAN analysis</p>
        </div>

        <div className="flex items-start gap-4">
          {/* Nearest Station */}
          <div>
            <h4 className="text-xs font-medium uppercase tracking-wider text-cyan mb-2">Nearest AQ Station</h4>
            <p className="text-sm">{incident.nearest_station_id || '—'}</p>
            <p className="text-xs text-muted/60">Distance-based nearest station</p>
          </div>

          {/* Distance */}
          <div>
            <h4 className="text-xs font-medium uppercase tracking-wider text-muted mb-2">Distance</h4>
            <p className="text-sm">
              {incident.distance_km !== null ? `${incident.distance_km} km` : '—'}
            </p>
          </div>
        </div>

        {/* Observation Times */}
        <div className="grid grid-cols-2 gap-4">
          <div>
            <h4 className="text-xs font-medium uppercase tracking-wider text-orange mb-2">Fire Observation</h4>
            <p className="text-sm">{incident.fire_observation_time ? new Date(incident.fire_observation_time).toLocaleString() : '—'}</p>
          </div>
          <div>
            <h4 className="text-xs font-medium uppercase tracking-wider text-cyan mb-2">AQ Observation</h4>
            <p className="text-sm">{incident.aq_observation_time ? new Date(incident.aq_observation_time).toLocaleString() : '—'}</p>
          </div>
        </div>

        {/* Pollutant Readings */}
        <div className="grid grid-cols-2 gap-4">
          <div>
            <h4 className="text-xs font-medium uppercase tracking-wider text-orange mb-2">PM2.5</h4>
            <p className="text-sm">
              {incident.pm25 !== null ? `${incident.pm25} μg/m³` : incident.pm25 === 0 ? '—' : 'Unavailable'}
            </p>
          </div>
          <div>
            <h4 className="text-xs font-medium uppercase tracking-wider text-orange mb-2">PM10</h4>
            <p className="text-sm">
              {incident.pm10 !== null ? `${incident.pm10} μg/m³` : incident.pm10 === 0 ? '—' : 'Unavailable'}
            </p>
          </div>
        </div>

        {/* Anomaly Status */}
        <div>
          <h4 className="text-xs font-medium uppercase tracking-wider text-cyan mb-2">Anomaly Status</h4>
          <p className="text-sm">
            {incident.aq_anomaly === 'anomalous'
              ? '🔴 Anomalous (elevated reading)'
              : incident.aq_anomaly === 'normal'
                ? '🟢 Normal'
                : '⚪ Unavailable'}
          </p>
        </div>

        {/* Wind Information */}
        <div>
          <h4 className="text-xs font-medium uppercase tracking-wider text-cyan mb-2">Wind</h4>
          <div className="grid grid-cols-3 gap-2 text-xs">
            <div>
              <strong>Speed:</strong> {incident.wind_speed !== null ? `${incident.wind_speed} m/s` : '—'}
            </div>
            <div>
              <strong>Direction:</strong> {incident.wind_direction !== null ? `${incident.wind_direction}° FROM` : '—'}
            </div>
            <div>
              <strong>Downwind:</strong> {incident.downwind_alignment ? 'Aligned' : 'Not aligned'}
            </div>
          </div>
        </div>

        {/* Priority Rationale */}
        <div>
          <h4 className="text-xs font-medium uppercase tracking-wider text-muted mb-2">Priority Rationale</h4>
          <p className="text-xs text-muted/80 line-clamp-3">
            {rationale || 'No rationale provided by backend'}
          </p>
        </div>

        {/* Disclaimer */}
        <div className="pt-4 border-t border-border/m50">
          <p className="text-xs text-muted/60">
            ⚠️ <strong>Disclaimer:</strong> This analysis identifies possible relationships using
            location, time, air-quality anomalies, and wind conditions. Correlation does not
            prove causation. A fire may be coincidental with air-quality changes. Always
            consult environmental authorities for official investigations.
          </p>
        </div>
      </div>
    </div>
  )
}
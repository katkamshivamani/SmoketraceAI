import React from 'react'

/**
 * AirQualityStationsTable - Searchable and filterable table of AQ stations
 * Shows PM2.5, PM10, anomaly status with colour-coded badges
 */
export const AirQualityStationsTable: React.FC<{
  stations: any[]
  anomalies: any[]
}> = ({ stations, anomalies }) => {
  // Build anomaly lookup set
  const anomalyIds = new Set(
    anomalies.map((a: any) => a.id || a.station_id || '')
  )

  const [search, setSearch] = React.useState('')
  const [filter, setFilter] = React.useState<'all' | 'anomalous' | 'normal'>('all')

  const filtered = stations.filter((station) => {
    const matchesSearch =
      !search ||
      station.name?.toLowerCase().includes(search.toLowerCase()) ||
      station.id?.toLowerCase().includes(search.toLowerCase())

    const isAnomaly = anomalyIds.has(station.id || '')

    const matchesFilter =
      filter === 'all' ? true : filter === 'anomalous' ? isAnomaly : !isAnomaly

    return matchesSearch && matchesFilter
  })

  const handleSearchChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setSearch(e.target.value)
  }

  const handleFilterChange = (value: string) => {
    setFilter(value)
  }

  return (
    <div className="bg-card border border-border rounded p-4">
      <div className="flex flex-col sm:flex-row gap-2 mb-4">
        <input
          type="text"
          placeholder="Search station name or ID..."
          value={search}
          onChange={handleSearchChange}
          className="flex-1 rounded border-border px-3 py-2 text-sm focus:outline-none focus:ring-cyan-500"
        />
        <select
          value={filter}
          onChange={(e) => handleFilterChange(e.target.value)}
          className="rounded border-border px-3 py-2 text-sm focus:outline-none focus:ring-cyan-500"
        >
          <option value="all">All</option>
          <option value="anomalous">Anomalous Only</option>
          <option value="normal">Normal Only</option>
        </select>
      </div>

      <div className="overflow-x-auto">
        <table className="min-w-full">
          <thead>
            <tr className="border-b border-border">
              <th className="text-left text-sm font-medium py-2 px-1 whitespace-nowrap">Station</th>
              <th className="text-left text-sm font-medium py-2 px-1 whitespace-nowrap">Location</th>
              <th className="text-left text-sm font-medium py-2 px-1 whitespace-nowrap">PM2.5</th>
              <th className="text-left text-sm font-medium py-2 px-1 whitespace-nowrap">PM10</th>
              <th className="text-left text-sm font-medium py-2 px-1 whitespace-nowrap">Anomaly</th>
              <th className="text-left text-sm font-medium py-2 px-1 whitespace-nowrap">Last Observation</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((station: any) => (
              <tr
                key={station.id}
                className="hover:bg-orange/5 transition-colors"
                style={{
                  backgroundColor: station.anomaly === 'anomalous' ? '#FF17441A' : undefined,
                }}
              >
                <td className="text-left text-xs py-1 px-1 font-medium">
                  {station.name || station.id || '—'}
                </td>
                <td className="text-left text-xs py-1 px-1">
                  {station.latitude?.toFixed(2)}, {station.longitude?.toFixed(2)}
                </td>
                <td className="text-left text-xs py-1 px-1">
                  {station.pm25 !== undefined ? `${station.pm25} μg/m³` : 'Unavailable'}
                </td>
                <td className="text-left text-xs py-1 px-1">
                  {station.pm10 !== undefined ? `${station.pm10} μg/m³` : 'Unavailable'}
                </td>
                <td className="text-left text-xs py-1 px-1">
                  {station.anomaly === 'anomalous' && (
                    <span className="px-2 py-0.5 rounded text-xs bg-red-500/20 text-red-400">
                      Anomalous
                    </span>
                  )}
                  {station.anomaly === 'normal' && (
                    <span className="px-2 py-0.5 rounded text-xs bg-green-500/20 text-green-400">
                      Normal
                    </span>
                  )}
                  {!(station.anomaly === 'anomalous' || station.anomaly === 'normal') && (
                    <span className="px-2 py-0.5 rounded text-xs bg-gray-600/30 text-gray-400">
                      —
                    </span>
                  )}
                </td>
                <td className="text-left text-xs py-1 px-1">
                  {station.last_observation ? new Date(station.last_observation).toLocaleString() : '—'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
import React from 'react'
import { LineChart, Line, Cell, ResponsiveContainer, XAxis, YAxis, Tooltip, Legend } from 'recharts'

/**
 * AirQualityChart - PM2.5/PM10 time series chart
 * Displays historical air quality data for a monitoring station
 */
export const AirQualityChart: React.FC<{
  data: any[]
  stationName: string
  showAnomaly?: boolean
}> = ({ data, stationName, showAnomaly = true }) => {
  if (!data || data.length === 0) {
    return <div className="h-64 flex items-center justify-center text-muted">No chart data available</div>
  }

  const sortedData = [...data].sort(
    (a: any, b: any) => new Date(a.timestamp).getTime() - new Date(b.timestamp).getTime()
  )

  return (
    <ResponsiveContainer width="100%" height={300}>
      <LineChart data={sortedData}>
        <XAxis
          dataKey="timestamp"
          type="category"
          label={({ label }: any) => <span className="text-xs text-muted">{label}</span>}
          domain={['0%', '100%']}
          stroke="#233149"
          fontSize={10}
        />
        <YAxis
          domain={['0', null]}
          label="PM2.5 (μg/m³)"
          stroke="#FF6B35"
          fontSize={10}
        />
        <Cell dataKey="pm25" stroke="#FF6B35" fill="#FF6B35" strokeWidth={2} />
        {showAnomaly && (
          <Cell
            dataKey="pm10"
            stroke="#E74C3C"
            fill="#E74C3C"
            strokeWidth={2}
          />
        )}
        <Tooltip
          labelFormatter={(value: any) => new Date(value).toLocaleDateString()}
          contentStyle={{ backgroundColor: '#151F30', borderColor: '#233149' }}
        />
        <Legend verticalAlign="top" height={36} />
      </LineChart>
    </ResponsiveContainer>
  )
}
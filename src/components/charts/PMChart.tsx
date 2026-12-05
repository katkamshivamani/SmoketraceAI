import React from 'react'
import { LineChart, Line, Cell, ResponsiveContainer, XAxis, YAxis, Tooltip, Legend } from 'recharts'

/**
 * PMChart - PM2.5/PM10 comparison chart
 * Shows both PM2.5 and PM10 trends for comparison
 */
export const PMChart: React.FC<{
  pm25Data: any[]
  pm10Data: any[]
  stationName: string
}> = ({ pm25Data, pm10Data, stationName }) => {
  const formatData = (raw: any[]) => {
    return raw.map((item: any) => ({
      timestamp: item.timestamp || item.time || '',
      pm25: item.pm25 ?? item.pm2_5 ?? null,
      pm10: item.pm10 ?? item.pm10_value ?? null,
    }))
  }

  const data25 = formatData(pm25Data)
  const data10 = formatData(pm10Data)

  if (data25.length === 0 && data10.length === 0) {
    return <div className="h-64 flex items-center justify-center text-muted">No PM data available</div>
  }

  return (
    <ResponsiveContainer width="100%" height={300}>
      <LineChart data={data25}>
        <XAxis
          dataKey="timestamp"
          type="category"
          label={({ label }: any) => <span className="text-xs text-muted rotate-90">{new Date(label).toLocaleDateString()}</span>}
          domain={['0%', '100%']}
        />
        <YAxis
          label="PM2.5 (μg/m³)"
          domain={[0, null]}
          stroke="#FF6B35"
        />
        <Line type="monotone" dataKey="pm25" stroke="#FF6B35" strokeWidth={2} activeDot={true} />
        <Cell dataKey="pm25" fill="#FF6B35" strokeWidth={0} />
        <Tooltip
          labelFormatter={(value: any) => new Date(value).toLocaleDateString()}
          contentStyle={{ backgroundColor: '#151F30', borderColor: '#233149' }}
        />
        <Legend verticalAlign="top" height={36} />
      </LineChart>
    </ResponsiveContainer>
  )
}
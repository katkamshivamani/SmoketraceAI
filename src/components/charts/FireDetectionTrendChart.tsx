import React from 'react'
import { LineChart, Line, Cell, ResponsiveContainer, XAxis, YAxis, Tooltip, DomainMore } from 'recharts'

/**
 * FireDetectionTrendChart - Fire detection time series chart
 * Shows daily/weekly fire detection counts
 */
export const FireDetectionTrendChart: React.FC<{
  timestamps: string[]
  counts: number[]
  height?: number
}> = ({ timestamps, counts, height = 250 }) => {
  if (!timestamps.length) {
    return <div className="h-[250px] flex items-center justify-center text-muted">No trend data available</div>
  }

  const sortedData = timestamps.map((ts, i) => ({
    timestamp: ts,
    count: counts[i] || 0,
  }))

  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={sortedData}>
        <XAxis
          dataKey="timestamp"
          type="category"
          label={({ label }: any) => (
            <span className="text-xs text-muted rotate-90">
              {new Date(label).toLocaleDateString()}
            </span>
          )}
          domain={['0%', '100%']}
          stroke="#233149"
          fontSize={10}
        />
        <YAxis
          domain={[0, null]}
          label="Detections"
          stroke="#FF6B35"
          fontSize={10}
        />
        <Line type="monotone" dataKey="count" stroke="#FF6B35" strokeWidth={2} activeDot={true} />
        <Cell dataKey="count" fill="#FF6B35" strokeWidth={0} />
        <Tooltip
          labelFormatter={(value: any) => new Date(value).toLocaleDateString()}
          contentStyle={{
            backgroundColor: '#151F30',
            borderColor: '#233149',
          }}
        />
      </LineChart>
    </ResponsiveContainer>
  )
}
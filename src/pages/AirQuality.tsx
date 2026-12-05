import React, { useEffect, useState } from 'react'
import { Card } from '@/components'
import { AirQualityStationsTable } from '@/components/tables/AirQualityStationsTable'
import { fetchAirQualityStations, fetchAirQualityAnomalies } from '@/api/airQualityApi'
import { DataFreshnessBadge } from '@/components/DataFreshnessBadge'
import { APIStatusIndicator } from '@/components/APIStatusIndicator'
import { LoadingSkeleton } from '@/components/LoadingSkeleton'
import { ErrorState } from '@/components/ErrorState'
import { EmptyState } from '@/components/EmptyState'

export const AirQuality: React.FC = () => {
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [stations, setStations] = useState<any[]>([])
  const [anomalies, setAnomalies] = useState<any[]>([])
  const [apiStatus, setAPIStatus] = useState<'connecting' | 'online' | 'offline'>('connecting')
  const [lastFetchTime, setLastFetchTime] = useState<Date | null>(null)

  useEffect(() => {
    const fetchData = async () => {
      setLoading(true)
      try {
        // Fetch stations
        const stationsResp = await fetch('/api/air-quality/stations')
        if (!stationsResp.ok) throw new Error('Air quality stations failed')
        const stationsData = await stationsResp.json()
        setStations(stationsData.data || stationsData || [])

        // Fetch anomalies
        const anomaliesResp = await fetch('/api/air-quality/anomalies')
        if (!anomaliesResp.ok) throw new Error('Air quality anomalies failed')
        const anomaliesData = await anomaliesResp.json()
        setAnomalies(anomaliesData.data || anomaliesData || [])

        setAPIStatus('online')
        setLastFetchTime(new Date())
      } catch (err) {
        console.error(err)
        setError((err as Error).message)
        setAPIStatus('offline')
      } finally {
        setLoading(false)
      }
    }

    fetchData()
  }, [])

  if (loading) {
    return <LoadingSkeleton className="h-[500px] w-full" />
  }

  if (error) {
    return <ErrorState message={error} retry={undefined} />
  }

  if (stations.length === 0 && anomalies.length === 0) {
    return <EmptyState title="No Air Quality Data" description="No stations or anomaly data available." />
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-4">
        <APIStatusIndicator status={apiStatus} />
        <DataFreshnessBadge lastFetch={lastFetchTime} />
      </div>

      {/* Anomaly Stations Summary */}
      <Card>
        <h3 className="text-sm font-semibold uppercase tracking-wider mb-3 flex items-center gap-2">
          <svg className="w-4 h-4 text-red-400" viewBox="0 0 24 24">
            <path d="M12 7v6l4 2-4 2v6h-8v-6l-4-2 4-2v-6h8zm0-4v2h8v-2H12zm0-4v2h4v-2H12z" />
          </svg>
          Air Quality Anomaly Stations
        </h3>
        <p className="text-sm text-muted">
          {anomalies.length} stations with PM2.5/PM10 anomalies
        </p>
      </Card>

      {/* Stations Table */}
      <Card>
        <h3 className="text-sm font-semibold uppercase tracking-wider mb-3 flex items-center gap-2">
          <svg className="w-4 h-4 text-cyan" viewBox="0 0 24 24">
            <path d="M12 7v6l4 2-4 2v6h-8v-6l-4-2 4-2v-6h8zm0-4v2h8v-2H12zm0-4v2h4v-2H12z" />
          </svg>
          Monitoring Stations
        </h3>
        <AirQualityStationsTable stations={stations} anomalies={anomalies} />
      </Card>

      {/* History Section */}
      {stations.length > 0 && (
        <div>
          <h3 className="text-sm font-semibold uppercase tracking-wider mb-3">
            Historical PM2.5/PM10 Data
          </h3>
          <p className="text-sm text-muted/60">
            Select a station from the table above to view historical data.
          </p>
        </div>
      )}
    </div>
  )
}
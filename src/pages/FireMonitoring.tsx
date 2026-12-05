import React, { useEffect, useState } from 'react'
import { Card } from '@/components'
import { DataFreshnessBadge } from '@/components/DataFreshnessBadge'
import { APIStatusIndicator } from '@/components/APIStatusIndicator'
import { LoadingSkeleton } from '@/components/LoadingSkeleton'
import { ErrorState } from '@/components/ErrorState'
import { EmptyState } from '@/components/EmptyState'
import { FireDetectionTable } from '@/components/tables/FireDetectionTable'
import { fetchFireDetections, fetchFireClusters, fetchFireTrend } from '@/api/firesApi'

export const FireMonitoring: React.FC = () => {
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [detections, setDetections] = useState<any[]>([])
  const [clusters, setClusters] = useState<any[]>([])
  const [trend, setTrend] = useState<any[]>([])
  const [apiStatus, setAPIStatus] = useState<'connecting' | 'online' | 'offline'>('connecting')
  const [lastFetchTime, setLastFetchTime] = useState<Date | null>(null)

  useEffect(() => {
    const fetchData = async () => {
      setLoading(true)
      try {
        // Fetch fire detections
        const firesResp = await fetch('/api/fires')
        if (!firesResp.ok) throw new Error('Fire detections failed')
        const firesData = await firesResp.json()
        setDetections(firesData.data || firesData || [])

        // Fetch clusters
        const clustersData = await fetchFireClusters()
        setClusters(clustersData.clusters || [])

        // Fetch trend
        const trendData = await fetchFireTrend()
        setTrend(trendData.counts || [])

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

  if (detections.length === 0 && clusters.length === 0) {
    return <EmptyState title="No Fire Data" description="No fire detections available." />
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-4">
        <APIStatusIndicator status={apiStatus} />
        <DataFreshnessBadge lastFetch={lastFetchTime} />
      </div>

      {/* Clusters Summary */}
      <Card>
        <h3 className="text-sm font-semibold uppercase tracking-wider mb-3 flex items-center gap-2">
          <svg className="w-4 h-4 text-orange" viewBox="0 0 24 24">
            <path d="M12 7v6l4 2-4 2v6h-8v-6l-4-2 4-2v-6h8zm0-4v2h8v-2H12zm0-4v2h4v-2H12z" />
          </svg>
          Fire Clusters
        </h3>
        <p className="text-sm text-muted">
          {clusters.length} clusters identified
        </p>
      </Card>

      {/* Fire Detection Table */}
      <Card>
        <h3 className="text-sm font-semibold uppercase tracking-wider mb-3 flex items-center gap-2">
          <svg className="w-4 h-4 text-orange" viewBox="0 0 24 24">
            <path d="M12 7v6l4 2-4 2v6h-8v-6l-4-2 4-2v-6h8zm0-4v2h8v-2H12zm0-4v2h4v-2H12z" />
          </svg>
          Fire Detections
        </h3>
        <FireDetectionTable
          detections={detections}
          availableFilters={[
            { label: 'Low', value: 'low' },
            { label: 'Medium', value: 'medium' },
            { label: 'High', value: 'high' },
          ]}
        />
      </Card>

      {/* Fire Trend Chart */}
      {trend.length > 0 && (
        <Card>
          <h3 className="text-sm font-semibold uppercase tracking-wider mb-3">
            Fire Detection Trend
          </h3>
          <FireDetectionTrendChart
            timestamps={trend.map((t: any) => t.timestamp || t.time || '')}
            counts={trend.map((t: any) => t.count || t.detections || 0)}
          />
        </Card>
      )}
    </div>
  )
}
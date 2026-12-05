import React, { useEffect, useState } from 'react'
import { Card, DashboardCard } from '../components'
import { IndiaMap } from '../components/map/IndiaMap'
import { FireDetectionTrendChart } from '../components/charts/FireDetectionTrendChart'
import { PMChart } from '../components/charts/PMChart'
import { DataFreshnessBadge } from '../components/DataFreshnessBadge'
import { APIStatusIndicator } from '../components/APIStatusIndicator'
import { LoadingSkeleton } from '../components/LoadingSkeleton'
import { ErrorState } from '../components/ErrorState'
import { EmptyState } from '../components/EmptyState'

export const Dashboard: React.FC = () => {
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [summary, setSummary] = useState<any>(null)
  const [recentIncidents, setRecentIncidents] = useState<any[]>([])
  const [fireTrend, setFireTrend] = useState<any[]>([])
  const [pmData, setPMData] = useState<any[]>([])
  const [apiStatus, setAPIStatus] = useState<'connecting' | 'online' | 'offline'>('connecting')
  const [lastFetchTime, setLastFetchTime] = useState<Date | null>(null)

  // Fetch data from backend APIs
  useEffect(() => {
    const fetchData = async () => {
      setLoading(true)
      try {
        // Dashboard summary
        const summaryResp = await fetch('/api/dashboard/summary')
        if (!summaryResp.ok) throw new Error('Dashboard summary failed')
        setSummary(await summaryResp.json())

        // Recent incidents
        const incidentsResp = await fetch('/api/incidents')
        if (!incidentsResp.ok) throw new Error('Incidents failed')
        setRecentIncidents(await incidentsResp.json())

        // Fire detection trend
        const trendResp = await fetch('/api/fires/trend')
        if (!trendResp.ok) throw new Error('Fire trend failed')
        setFireTrend(await trendResp.json())

        // PM2.5/PM10 data
        const pmResp = await fetch('/api/air-quality/pm')
        if (!pmResp.ok) throw new Error('PM data failed')
        setPMData(await pmResp.json())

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
    return <LoadingSkeleton className="h-[600px] w-full" />
  }

  if (error) {
    return <ErrorState message={error} retry={undefined} />
  }

  if (!summary) {
    return <EmptyState title="No Dashboard Data" description="Loading summary cards..." />
  }

  return (
    <div className="p-6 md:p-8">
      <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-4">
        {/* Summary Cards */}
        <DashboardCard>
          <h3 className="text-sm font-semibold uppercase tracking-wider mb-3">Active Fire Detections</h3>
          <p className="text-3xl font-bold">{summary.active_fires ?? 0}</p>
          <p className="text-sm text-muted">Total active fire detections across India</p>
        </DashboardCard>

        <DashboardCard>
          <h3 className="text-sm font-semibold uppercase tracking-wider mb-3">Fire Hotspot Clusters</h3>
          <p className="text-3xl font-bold">{summary.hotspot_clusters ?? 0}</p>
          <p className="text-sm text-muted">Identified fire clusters requiring investigation</p>
        </DashboardCard>

        <DashboardCard>
          <h3 className="text-sm font-semibold uppercase tracking-wider mb-3">Air Quality Anomalies</h3>
          <p className="text-3xl font-bold">{summary.aq_anomalies ?? 0}</p>
          <p className="text-sm text-muted">Stations with PM2.5/PM10 anomalies detected</p>
        </DashboardCard>

        <DashboardCard>
          <h3 className="text-sm font-semibold uppercase tracking-wider mb-3">Investigation Priority Alerts</h3>
          <p className="text-3xl font-bold">{summary.priority_alerts ?? 0}</p>
          <p className="text-sm text-muted">High-priority incidents requiring immediate action</p>
        </DashboardCard>
      </div>

      <div className="mt-8 grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">
        {/* India Map */}
        <IndiaMap />

        {/* Fire Detection Trend Chart */}
        <FireDetectionTrendChart />

        {/* PM2.5 / PM10 Chart */}
        <PMChart />

        {/* Recent Incidents */}
        <div className="grid lg:col-span-2">
          <Card>
            <h3 className="text-sm font-semibold uppercase tracking-wider mb-3 flex items-center gap-2">
              <svg className="w-4 h-4 text-orange" viewBox="0 0 24 24">
                <path d="M12 7v6l4 2-4 2v6h-8v-6l-4-2 4-2v-6h8zm0-4v2h8v-2H12zm0-4v2h4v-2H12z" />
              </svg>
              Recent Incidents
            </h3>
            <div className="h-96 overflow-y-auto">
              {recentIncidents.length === 0 ? (
                <EmptyState title="No Recent Incidents" description="No incidents found. Check back later for updates." />
              ) : (
                <ul className="space-y-2 text-sm">
                  {recentIncidents.slice(0, 10).map((incident: any) => (
                    <li key={incident.id} className="px-3 py-2 rounded-md hover:bg-orange/10 transition-colors">
                      <div className="flex items-center gap-3">
                        <span className="w-2 h-2 rounded-full bg-{incident.priority === 'HIGH' ? 'alertRed' : 'green'}"></span>
                        <span>{incident.location || 'Unknown location'}</span>
                        <span className="text-orange font-medium">{incident.priority || '—'}</span>
                      </div>
                      <div className="text-muted/60 text-xs">{new Date(incident.timestamp).toLocaleString()}</div>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </Card>
        </div>
      </div>

      {/* API Status and Data Freshness */}
      <div className="mt-8 pt-8 border-t border-border">
        <div className="flex items-center gap-4">
          <APIStatusIndicator status={apiStatus} />
          <DataFreshnessBadge lastFetch={lastFetchTime} />
        </div>
      </div>
    </div>
  )
}
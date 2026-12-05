import React, { useEffect, useState } from 'react'
import { Card } from '@/components'
import { DataFreshnessBadge } from '@/components/DataFreshnessBadge'
import { APIStatusIndicator } from '@/components/APIStatusIndicator'
import { IncidentCard } from '@/components/IncidentCard'
import { fetchIncidents, fetchIncidentById } from '@/api/incidentsApi'
import { WindIndicator } from '@/components/WindIndicator'
import { LoadingSkeleton } from '@/components/LoadingSkeleton'
import { ErrorState } from '@/components/ErrorState'
import { EmptyState } from '@/components/EmptyState'

const PRIORITY_LABELS = {
  HIGH: 'HIGH',
  MEDIUM: 'MEDIUM',
  LOW: 'LOW',
  'INSUFFICIENT EVIDENCE': 'Insufficient Evidence',
}

const PRIORITY_COLORS = {
  HIGH: 'red-500',
  MEDIUM: 'orange-500',
  LOW: 'green-500',
  'INSUFFICIENT EVIDENCE': 'muted',
}

export const IncidentAnalysis: React.FC = () => {
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [incidents, setIncidents] = useState<any[]>([])
  const [selectedIncident, setSelectedIncident] = useState<any | null>(null)
  const [apiStatus, setAPIStatus] = useState<'connecting' | 'online' | 'offline'>('connecting')
  const [lastFetchTime, setLastFetchTime] = useState<Date | null>(null)

  useEffect(() => {
    const fetchData = async () => {
      setLoading(true)
      try {
        const incidentsResp = await fetch('/api/incidents')
        if (!incidentsResp.ok) throw new Error('Incidents failed')
        const incidentsData = await incidentsResp.json()
        setIncidents(incidentsData.data || incidentsData || [])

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

  if (incidents.length === 0) {
    return <EmptyState title="No Incidents" description="No incident analysis data available. Check back later for updates." />
  }

  // Handle selection change
  const handleSelectIncident = (incident: any) => {
    setSelectedIncident(incident)
  }

  if (!selectedIncident) {
    // Display list of incidents
    return (
      <div className="space-y-6">
        <div className="flex items-center gap-4">
          <APIStatusIndicator status={apiStatus} />
          <DataFreshnessBadge lastFetch={lastFetchTime} />
        </div>

        <Card>
          <h3 className="text-sm font-semibold uppercase tracking-wider mb-3 flex items-center gap-2">
            <svg className="w-4 h-4 text-red-500" viewBox="0 0 24 24">
              <path d="M12 7v6l4 2-4 2v6h-8v-6l-4-2 4-2v-6h8zm0-4v2h8v-2H12zm0-4v2h4v-2H12z" />
            </svg>
            Incident Analysis
          </h3>
          <p className="text-sm text-muted">
            {incidents.length} incidents ready for investigation
          </p>
        </Card>

        <div>
          {incidents.map((incident: any) => (
            <div
              key={incident.id}
              className="bg-card border border-border rounded p-4 mb-2 cursor-pointer hover:bg-orange/10 transition-colors"
              onClick={() => handleSelectIncident(incident)}
            >
              <div className="flex items-center gap-3">
                <span className="w-2 h-2 rounded-full bg-red-500"></span>
                <div>
                  <p className="font-medium">{incident.location || 'Unknown location'}</p>
                  <p className="text-xs text-muted/60">
                    Priority: {PRIORITY_COLORS[incident.priority as keyof typeof PRIORITY_COLORS] ||
                      'muted'}
                    {PRIORITY_LABELS[incident.priority as keyof typeof PRIORITY_LABELS]}
                  </p>
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    )
  }

  // Detail view for selected incident
  const incident = selectedIncident

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-4">
        <APIStatusIndicator status={apiStatus} />
        <DataFreshnessBadge lastFetch={lastFetchTime} />
      </div>

      <Card>
        <IncidentCard
          incident={incident}
          onPriorityChange={(priority) => {
            // Could trigger re-analysis or confirmation
            console.log('Priority updated to:', priority)
          }}
        />
      </Card>

      {/* Mini-map showing cluster-station-wind relationship */}
      {/* Would need map component integration - placeholder for now */}
      {/* <IndiaMap ... /> */}
    </div>
  )
}
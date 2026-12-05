import React from 'react'

/**
 * DataFreshnessBadge - Shows how recent the API data is
 * States: fresh (green), delayed (cyan), stale (orange), unavailable (gray)
 */
export const DataFreshnessBadge: React.FC<{
  lastFetch: string | Date | null
  maxAgeMs?: number
}> = ({ lastFetch, maxAgeMs = 300000 }) => {
  const status = 'fresh' // Will be computed
  const colors = {
    fresh: 'green',
    delayed: 'cyan',
    stale: 'orange',
    unavailable: 'muted',
  }
  const labels = {
    fresh: 'Fresh',
    delayed: 'Delayed',
    stale: 'Stale',
    unavailable: 'Unavailable',
  }

  const freshness = lastFetch
    ? (() => {
        const age = Math.abs(new Date().getTime() - new Date(lastFetch).getTime())
        if (age < maxAgeMs) return 'fresh' as const
        if (age < maxAgeMs * 3) return 'delayed' as const
        return 'stale' as const
      })()
    : 'unavailable'

  const badgeClass = `
    inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium
    ${colors[freshness]}
    text-white/90
  `

  return (
    <span className={badgeClass}>
      {labels[freshness as keyof typeof labels]}
    </span>
  )
}
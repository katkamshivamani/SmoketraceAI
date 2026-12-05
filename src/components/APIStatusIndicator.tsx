import React from 'react'

/**
 * APIStatusIndicator - Shows backend connection status
 * Uses green for online, red for offline, gray for unknown
 */
export const APIStatusIndicator: React.FC<{
  status: 'online' | 'offline' | 'connecting'
}> = ({ status }) => {
  const statusMap: Record<'online' | 'offline' | 'connecting', {
    bg: string
    text: string
    class: string
  }> = {
    online: {
      bg: 'green',
      text: 'Online',
      class: 'ring-green-500',
    },
    offline: {
      bg: 'red',
      text: 'Offline',
      class: 'ring-red-500',
    },
    connecting: {
      bg: 'orange',
      text: 'Connecting',
      class: 'ring-orange-500',
    },
  }

  const s = statusMap[status]
  // Safely access bg - should always exist due to type guard
  const bgValue = s?.bg || 'muted'
  const bgClass = `inline-flex items-center rounded-full px-3 py-1.5 text-xs font-medium ${bgValue} text-white/90 ring-1 ${s?.class || ''}`
  const textClass = `font-medium`

  return (
    <span className={bgClass}>
      {s?.text || '—'}
    </span>
  )
}
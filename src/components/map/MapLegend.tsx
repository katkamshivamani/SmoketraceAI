import React from 'react'

/**
 * MapLegend - Legend component for the India map
 * Shows marker types and their meanings
 */
export const MapLegend: React.FC = () => {
  const legendItems = [
    {
      icon: 'path d="M12 7v6l4 2-4 2v6h-8v-6l-4-2 4-2v-6h8zm0-4v2h8v-2H12zm0-4v2h4v-2H12z"',
      color: 'orange',
      label: 'Fire Detection',
    },
    {
      icon: 'path d="M12 4v7l1 2h-2l-1-2h-2l-1 2h-2l-1-2H5"',
      color: 'orange',
      fillOpacity: '0.3',
      label: 'Fire Cluster',
    },
    {
      icon: 'path d="M12 7v6l4 2-4 2v6h-8v-6l-4-2 4-2v-6h8zm0-4v2h8v-2H12zm0-4v2h4v-2H12z"',
      color: 'cyan',
      label: 'AQ Monitoring Station',
    },
    {
      icon: 'path d="M12 7v6l4 2-4 2v6h-8v-6l-4-2 4-2v-6h8zm0-4v2h8v-2H12zm0-4v2h4v-2H12z"',
      color: 'red',
      label: 'AQ Anomaly',
    },
    {
      icon: 'path d="M12 3L2 12h3v9L12 21L20 12L13 3H12z"',
      color: 'green',
      label: 'Normal Conditions',
    },
  ]

  return (
    <div className="fixed top-6 left-6 bg-card border border-border rounded px-4 py-3 z-30 min-w-56">
      <h5 className="text-sm font-semibold mb-3">Legend</h5>
      <div className="space-y-1.5 text-xs">
        {legendItems.map((item, i) => (
          <div key={i} className="flex items-center gap-2">
            <svg
              className={`w-3 h-3 ${item.color.includes('M12') ? '' : ''}`}
              viewBox="0 0 24 24"
            >
              <use href={`/icons.svg#${item.icon.split('"')[1].split('"')[0]}`} />
            </svg>
            <span className="text-gray-300">{item.label}</span>
          </div>
        ))}
      </div>
    </div>
  )
}
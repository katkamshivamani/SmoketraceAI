import React from 'react'

/**
 * FireDetectionTable - Searchable, filterable table of fire detections
 * Supports column sorting, pagination, and confidence filtering
 */
export const FireDetectionTable: React.FC<{
  detections: any[]
  onViewDetail?: (detection: any) => void
  availableFilters?: { label: string; value: string }[]
}> = ({ detections, onViewDetail, availableFilters }) => {
  const [filters, setFilters] = React.useState({
    confidence: undefined,
    search: '',
  })
  const [page, setPage] = React.useState(1)
  const [pageSize, setPageSize] = React.useState(10)

  const filtered = detections.filter((det) => {
    const matchesSearch =
      !filters.search ||
      (det.latitude?.toString().includes(filters.search) ||
        det.longitude?.toString().includes(filters.search) ||
        (det.cluster_id?.includes(filters.search) || ''))
    const matchesFilter =
      !filters.confidence ||
      (det.confidence === filters.confidence)
    return matchesSearch && matchesFilter
  })

  const total = filtered.length
  const start = (page - 1) * pageSize
  const end = start + pageSize
  const pageData = filtered.slice(start, end)

  const handleSearchChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setFilters({ ...filters, search: e.target.value })
    setPage(1)
  }

  const handleFilterChange = (value: string | undefined) => {
    setFilters({ ...filters, confidence: value })
    setPage(1)
  }

  return (
    <div className="bg-card border border-border rounded p-4 mb-6">
      <div className="flex flex-col sm:flex-row gap-3 mb-4">
        {/* Search input */}
        <div className="flex-1">
          <input
            type="text"
            placeholder="Search location, cluster ID..."
            value={filters.search}
            onChange={handleSearchChange}
            className="w-full rounded border-border px-3 py-2 text-sm focus:outline-none focus:ring-orange-500"
          />
        </div>

        {/* Confidence filter */}
        {availableFilters && availableFilters.length > 0 && (
          <div className="flex items-center gap-2">
            <span className="text-sm text-muted">Confidence:</span>
            <select
              value={filters.confidence || 'All'}
              onChange={(e) => handleFilterChange(e.target.value)}
              className="rounded border-border px-2 py-1 text-sm focus:outline-none focus:ring-orange-500"
            >
              <option value="">All</option>
              {availableFilters.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      {/* Table */}
      <div className="overflow-x-auto">
        <table className="min-w-full">
          <thead>
            <tr className="border-b border-border">
              <th className="text-left text-sm font-medium py-2 px-1 whitespace-nowrap">Location</th>
              <th className="text-left text-sm font-medium py-2 px-1 whitespace-nowrap">FRP (MW)</th>
              <th className="text-left text-sm font-medium py-2 px-1 whitespace-nowrap">Confidence</th>
              <th className="text-left text-sm font-medium py-2 px-1 whitespace-nowrap">Cluster</th>
              <th className="text-left text-sm font-medium py-2 px-1 whitespace-nowrap">Timestamp</th>
              <th className="text-left text-sm font-medium py-2 px-1 whitespace-nowrap">Actions</th>
            </tr>
          </thead>
          <tbody>
            {pageData.map((det: any) => (
              <tr key={det.id} className="hover:bg-orange/5 transition-colors">
                <td className="text-left text-xs py-1 px-1">
                  {det.latitude?.toFixed(2)}, {det.longitude?.toFixed(2)}
                </td>
                <td className="text-left text-xs py-1 px-1">
                  {det.frp !== undefined ? det.frp : 'N/A'}
                </td>
                <td className="text-left text-xs py-1 px-1">
                  {det.confidence ? (
                    <span className="text-orange font-medium">
                      {det.confidence.charAt(0).toUpperCase() + det.confidence.slice(1)}
                    </span>
                  ) : (
                    <span className="text-muted/60">—</span>
                  )}
                </td>
                <td className="text-left text-xs py-1 px-1">
                  {det.cluster_id || '—'}
                </td>
                <td className="text-left text-xs py-1 px-1">
                  {det.timestamp ? new Date(det.timestamp).toLocaleString() : '—'}
                </td>
                <td className="text-left text-xs py-1 px-1">
                  {onViewDetail ? (
                    <button
                      onClick={() => onViewDetail(det)}
                      className="text-orange underline hover:text-orange/90 text-xs"
                    >
                      View
                    </button>
                  ) : (
                    '—'
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      {total > pageSize && (
        <div className="flex justify-center gap-2 mt-4">
          <button
            onClick={() => setPage(Math.max(1, page - 1))}
            disabled={page === 1}
            className="px-3 py-1 rounded border-border text-sm hover:bg-orange/10 transition-colors"
          >
            Prev
          </button>
          <span className="text-sm text-muted">
            {start + 1}-{Math.min(end, total)} of {total}
          </span>
          <button
            onClick={() => setPage(page + 1)}
            disabled={end >= total}
            className="px-3 py-1 rounded border-border text-sm hover:bg-orange/10 transition-colors"
          >
            Next
          </button>
        </div>
      )}
    </div>
  )
}
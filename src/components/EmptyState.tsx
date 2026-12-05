import React from 'react'

/**
 * EmptyState - Shows when no data is available
 * Can be customized with title, description, and action button
 */
export const EmptyState: React.FC<{
  title: string
  description?: string
  actionLabel?: string
  onAction?: () => void
}> = ({ title, description, actionLabel, onAction }) => {
  const classes = `
    text-center py-12
    text-gray-400/60
  `

  return (
    <div className={classes}>
      <h3 className="text-lg font-semibold text-gray-300 mb-2">{title}</h3>
      {description && (
        <p className="text-gray-500/70 mb-6">{description}</p>
      )}
      {actionLabel && onAction ? (
        <Button variant="outline" onClick={onAction}>
          {actionLabel}
        </Button>
      ) : null}
    </div>
  )
}
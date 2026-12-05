import React from 'react'

/**
 * LoadingSkeleton - Generic skeleton loader for cards and sections
 * Supports custom height/width via CSS classes
 */
export const LoadingSkeleton: React.FC<{
  className?: string
  tag?: 'div' | 'section' | 'card'
}> = ({ className, tag: Tag = 'div' }) => {
  const skeletonClass = `
    animate-bounce bg-gray-700/50 rounded border-border/50
    min-h-[20px] max-w-[70%] mb-3
  `

  return (
    <Tag className={`${skeletonClass} ${className}`} />
  )
}
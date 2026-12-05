import React from 'react'
import { Button } from '@/components/ui/button'

/**
 * ErrorState - Shows error message with retry option
 * Called when API calls fail
 */
export const ErrorState: React.FC<{
  message: string
  retry?: () => void
  backToDemo?: () => void
}> = ({ message, retry, backToDemo }) => {
  const handleRetry = () => {
    retry?.()
    backToDemo?.()
  }

  return (
    <div className="bg-red-500/20 border-l-4 border-red-500 rounded p-6 mb-6">
      <div className="flex items-start gap-3">
        <div className="w-8 h-8 flex-shrink-0 flex justify-center items-center">
          <svg className="w-4 h-4 text-red-400" viewBox="0 0 24 24">
            <path d="M12 1L3 5v6c0 5.55 3.84 10.74 9 12 5.16-1.26 9-6.45 9-12V5l-9-4zm0 0v12l6-2v-6zm6 0c0-2.21-1.13-4.1-2.83-5.3L18.3 4.3C17.37 3.34 15.55 3 13.78 3 6.64 3 1 5.39 1 8.22s5.1 5. 7.22 7.38c1.72-3.25 2.83-5.3 2.83-5.3z" />
          </svg>
        </div>
        <div className="flex-1 min-w-0">
          <p className="text-sm text-red-300">{message}</p>
        </div>
      </div>
    </div>
  )
}
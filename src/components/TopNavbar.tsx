import React from 'react'

export const TopNavbar: React.FC = () => {
  return (
    <nav className="bg-card border-b border-border sticky top-0 z-20">
      <div className="max-w-7xl mx-auto flex items-center justify-between h-16 px-6">
        <div className="flex items-center gap-3">
          <svg className="w-6 h-6 text-orange" viewBox="0 0 24 24">
            <path d="M12 7v6l4 2-4 2v6h-8v-6l-4-2 4-2v-6h8zm0-4v2h8v-2H12zm0-4v2h4v-2H12z" />
          </svg>
          <span className="text-xl font-display font-bold tracking-wider">SmokeTrace AI</span>
        </div>
        <div className="flex items-center gap-4">
          <span className="text-sm text-muted">v2.0.0</span>
          <a href="/about" className="text-sm text-muted hover:text-orange transition-colors">
            About
          </a>
        </div>
      </div>
    </nav>
  )
}
import React from 'react'
import { Link } from 'react-router-dom'

export const Sidebar: React.FC = () => {
  const navItems = [
    { path: '/', label: 'Dashboard', icon: 'Layout' },
    { path: '/fires', label: 'Fire Monitoring', icon: 'Fire' },
    { path: '/air-quality', label: 'Air Quality', icon: 'Airplay' },
    { path: '/incidents', label: 'Incident Analysis', icon: 'Map' },
    { path: '/about', label: 'About', icon: 'Info' },
  ]

  return (
    <aside className="fixed left-0 top-16 h-screen w-64 bg-card border-r border-border flex-shrink-0 px-3 pt-6">
      <nav className="space-y-2">
        {navItems.map((item) => (
          <Link
            key={item.path}
            to={item.path}
            className="flex items-center gap-3 rounded-md px-3 py-2 text-sm text-muted hover:text-white hover:bg-orange/20 transition-colors focus:outline-none focus:ring-2 focus:ring-orange/30 focus:ring-offset-card data-[state=active]:bg-orange/20 data-[state=active]:text-orange"
          >
            <svg className="w-4 h-4" viewBox="0 0 24 24">
              <use href={`/icons.svg#${item.icon}`} />
            </svg>
            <span className="hidden md:block">{item.label}</span>
          </Link>
        ))}
      </nav>
    </aside>
  )
}
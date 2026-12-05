import React from 'react'
import { BrowserRouter as Router, Routes, Route } from 'react-router-dom'
import Dashboard from './pages/Dashboard'
import FireMonitoring from './pages/FireMonitoring'
import AirQuality from './pages/AirQuality'
import IncidentAnalysis from './pages/IncidentAnalysis'
import About from './pages/About'

const App: React.FC = () => {
  return (
    <Router>
      <div className="min-h-screen bg-navy text-white">
        <TopNavbar />
        <Sidebar />
        <main className="flex-1 p-6 md:p-8 max-w-7xl mx-auto">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/fires" element={<FireMonitoring />} />
            <Route path="/air-quality" element={<AirQuality />} />
            <Route path="/incidents" element={<IncidentAnalysis />} />
            <Route path="/about" element={<About />} />
          </Routes>
        </main>
      </div>
    </Router>
  )
}

export default App
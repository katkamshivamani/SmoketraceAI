import React from 'react'

/**
 * About SmokeTrace AI Page
 * 
 * Explains the environmental problem, solution, data sources,
 * algorithms, limitations, and responsible interpretation.
 */

export const About: React.FC = () => {
  return (
    <div className="max-w-7xl mx-auto p-6">
      <div className="bg-card border border-border rounded p-8">
        <h2 className="text-2xl font-display font-bold mb-8">About SmokeTrace AI</h2>

        {/* Environmental Problem Section */}
        <div className="mb-8">
          <h3 className="text-xl font-semibold text-orange mb-4">Environmental Problem</h3>
          <p className="text-muted/60 leading-relaxed">
            Wildfire smoke and air pollution pose significant threats to environmental
            health and public safety. Rapid identification of pollution hotspots and
            their potential connection to fire events is critical for authorities to
            prioritise investigations and protect communities. Traditional monitoring
            methods often lack the geospatial and temporal integration needed to
            establish these relationships efficiently.
          </p>
        </div>

        {/* Solution Section */}
        <div className="mb-8">
          <h3 className="text-xl font-semibold text-cyan mb-4">SmokeTrace AI Solution</h3>
          <p className="text-muted/60 leading-relaxed">
            SmokeTrace AI combines satellite fire detections from NASA FIRMS, air-quality
            measurements from OpenAQ, and weather/wind data from Open-Meteo into a
            unified intelligence platform. Using AI/ML algorithms and geospatial analysis,
            the system identifies potential fire-related pollution hotspots and assigns
            investigation priorities based on location, time, anomaly detection, and
            wind conditions.
          </p>
          <ul className="mt-4 space-y-2 text-sm text-muted/80">
            <li>DBSCAN clustering for fire hotspot identification</li>
            <li>Isolation Forest for anomaly detection</li>
            <li>Geospatial distance and wind alignment analysis</li>
            <li>Real-time data integration from multiple sources</li>
          </ul>
        </div>

        {/* Data Sources Section */}
        <div className="mb-8">
          <h3 className="text-xl font-semibold text-green mb-4">Data Sources</h3>
          <div className="grid grid-cols-2 gap-4 mb-4">
            <div>
              <h4 className="font-medium">NASA FIRMS</h4>
              <p className="text-muted/60 text-sm">
                Active Fire Data - provides near-real-time fire detection data from
                satellite sensors (MODIS and VIIRS).
              </p>
              <a
                href="https://firms.modaps.eosdis.nasa.gov/"
                target="_blank"
                rel="noopener noreferrer"
                className="text-orange underline hover:text-orange/90 text-sm mt-1"
              >
                nasa.gov/firms
              </a>
            </div>
            <div>
              <h4 className="font-medium">OpenAQ</h4>
              <p className="text-muted/60 text-sm">
                Open Air Quality - provides open access to air quality measurements
                from monitoring stations worldwide.
              </p>
              <a
                href="https://openaq.org/"
                target="_blank"
                rel="noopener noreferrer"
                className="text-cyan underline hover:text-cyan/90 text-sm mt-1"
              >
                openaq.org
              </a>
            </div>
            <div>
              <h4 className="font-medium">Open-Meteo</h4>
              <p className="text-muted/60 text-sm">
                Free weather API providing current conditions, forecasts, and historical
                data for any location on Earth.
              </p>
              <a
                href="https://open-meteo.com/"
                target="_blank"
                rel="noopener noreferrer"
                className="text-cyan underline hover:text-cyan/90 text-sm mt-1"
              >
                open-meteo.com
              </a>
            </div>
          </div>
        </div>

        {/* Algorithms Section */}
        <div className="mb-8">
          <h3 className="text-xl font-semibold text-orange mb-4">Algorithms</h3>
          <p className="text-muted/60 leading-relaxed mb-4">
            SmokeTrace AI employs advanced computational methods to analyse multi-source
            geospatial data:
          </p>
          <div className="grid grid-cols-3 gap-3">
            <div>
              <div className="bg-orange/10 border border-orange/20 rounded p-3">
                <div className="text-orange font-semibold mb-1">DBSCAN</div>
                <p className="text-xs text-muted/60">
                  Density-based spatial clustering of applications with noise. Identifies
                  fire hotspot clusters based on spatial proximity and temporal proximity.
                </p>
              </div>
            </div>
            <div>
              <div className="bg-cyan/10 border border-cyan/20 rounded p-3">
                <div className="text-cyan font-semibold mb-1">Isolation Forest</div>
                <p className="text-xs text-muted/60">
                  Isolates observations by randomly selecting a feature and then randomly
                  selecting a split value between the feature's observed values. Used for
                  detecting AQ anomaly stations.
                </p>
              </div>
            </div>
            <div>
              <div className="bg-green/10 border border-green/20 rounded p-3">
                <div className="text-green font-semibold mb-1">Geospatial Analysis</div>
                <p className="text-xs text-muted/60">
                  Calculates distances between fire clusters and monitoring stations,
                  determines wind direction and downwind alignment, and computes priority
                  scores based on combined factors.
                </p>
              </div>
            </div>
          </div>
        </div>

        {/* Limitations Section */}
        <div className="mb-8">
          <h3 className="text-xl font-semibold text-red-400 mb-4">Limitations</h3>
          <ul className="space-y-2 text-sm text-muted/80">
            <li>
              Correlation does not imply causation: The system identifies possible
              relationships but cannot definitively prove that a fire caused an
              air-quality increase.
            </li>
            <li>
              Data gaps: Satellite overpass frequency, station coverage limitations,
              and missing measurements may result in incomplete analysis.
            </li>
            <li>
              Wind variability: Short-term wind shifts not captured by periodic data
              updates may affect downwind alignment accuracy.
            </li>
            <li>
              Environmental factors: Other pollution sources (industrial, traffic,
              dust) may contribute to air-quality changes unrelated to fires.
            </li>
          </ul>
        </div>

        {/* Responsible Interpretation Section */}
        <div>
          <h3 className="text-xl font-semibold text-muted mb-4">Responsible Interpretation</h3>
          <p className="text-muted/60 leading-relaxed">
            SmokeTrace AI is designed as an incident-intelligence prioritisation tool.
            It assists authorities in deciding which incidents to investigate first
            based on available evidence. The system should always be used in conjunction
            with ground-truth validation, local expertise, and official environmental
            monitoring protocols.
          </p>
          <p className="mt-4 text-sm text-muted/60">
            <strong>Key principle:</strong> Identify potential relationships. Do not
            claim definitive causation. When evidence is insufficient, flag incidents
            as 'INSUFFICIENT EVIDENCE' rather than making assumptions.
          </p>
        </div>
      </div>
    </div>
  )
}
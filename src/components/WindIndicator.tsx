import React from 'react'

/**
 * WindIndicator - Visual wind direction indicator
 * Shows wind direction as an arrow with speed label
 * Meteorological wind direction: where wind comes FROM
 */
export const WindIndicator: React.FC<{
  direction: number // degrees from north (0 = North, 90 = East)
  speed: number // m/s
  label?: string
}> = ({ direction, speed, label }) => {
  // Calculate rotation: wind direction FROM north, but SVG 0° is up (North)
  // We need to rotate so the arrow points in the direction the wind is going TO
  // Wind FROM north = going South = 180° rotation
  // Wind FROM east = going West = 90° rotation
  // Formula: rotate = direction - 90 (so arrow points TO the direction wind is going TO)
  const rotation = direction - 90

  return (
    <div
      className="flex flex-col items-center gap-1 pt-2"
      style={{
        transform: `rotate(${rotation}deg)`,
      }}
    >
      <svg className="w-6 h-6 text-cyan" viewBox="0 0 24 24">
        <path
          d="M12 2l4.59 8.52c.51.95.06 2.23-.05 3.04l-1.42 1.06c-.57.43-1.87.09-2.3-.42l-1.24-2.08a12.28 12.28 0 0 0-2.06-2.37L8.7 9.15a12.25 12.25 0 0 0-.53-2.08l-1.36-2.35c-.47-.84-.08-2.22.88-2.59l2.26-1.08ZM12 22L4.59 13.48c-.51-.95-.06-2.23.05-3.04l1.42-1.06c.57-.43 1.87-.09 2.3.42l1.24 2.08a12.28 12.28 0 0 0 2.06 2.37l1.63 2.85c.53 2.08.06 4.56-.53 5.95l-1.36 2.35c-.47.84-.88 1.43-1.16 1.98l-2.26 1.08Z"
          />
        <path
          d="M2 12h3l4.54-8.05L17 5.5l3.06 5.45L19 9l2.14 1.55L13.78 18.85L12 22H2z"
        />
      </svg>
      <span className="text-xs text-cyan/80">
        {speed.toFixed(1)} m/s
      </span>
      {label && (
        <span className="text-xs text-cyan/80">
          {label}
        </span>
      )}
    </div>
  )
}
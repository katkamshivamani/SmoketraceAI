/** @type {import('tailwindcss').config} */
module.exports = {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        navy: "#0B1220",
        card: "#151F30",
        border: "#233149",
        fire: "#FF6B35",
        fireDark: "#CC4A25",
        alertRed: "#E74C3C",
        alertLight: "#F8D7DA",
        cyan: "#00B4D8",
        cyanLight: "#E0F7FA",
        green: "#27AE60",
        greenLight: "#D5F5E3",
        muted: "#8892B0",
        mutedLight: "#A8B2D1",
        orange: "#FF8C00",
        yellow: "#FDD835",
      },
      fontFamily: {
        display: ["Inter", "system-ui", "sans-serif"],
        mono: ["SF Mono", "Fira Mono", "monospace"],
      },
    },
  },
  plugins: [],
}
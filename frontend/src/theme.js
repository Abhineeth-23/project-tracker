export const DEFAULT_THEME = { color: '#193099', accent: '#6fb733' }

// Dark enough for white text on top, each with an accent that suits it
export const THEME_PRESETS = [
  { label: 'Navy', color: '#193099', accent: '#6fb733' },
  { label: 'Blue', color: '#1e40af', accent: '#3b82f6' },
  { label: 'Teal', color: '#115e59', accent: '#0d9488' },
  { label: 'Green', color: '#166534', accent: '#16a34a' },
  { label: 'Purple', color: '#5b21b6', accent: '#8b5cf6' },
  { label: 'Maroon', color: '#881337', accent: '#e11d48' },
  { label: 'Brown', color: '#7c2d12', accent: '#ea580c' },
  { label: 'Slate', color: '#1e293b', accent: '#64748b' }
]

// CSS variables used by the dashboards as bg-[var(--brand)] and so on
export const themeVars = (theme) => {
  const { color, accent } = theme || DEFAULT_THEME
  return {
    '--brand': color,
    '--brand-dark': `color-mix(in srgb, ${color} 78%, black)`,
    '--brand-soft': `color-mix(in srgb, ${color} 8%, white)`,
    '--accent': accent,
    '--accent-dark': `color-mix(in srgb, ${accent} 86%, black)`
  }
}

export const hexToRgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16))

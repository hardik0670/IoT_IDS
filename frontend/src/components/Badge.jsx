import React from 'react'
import { tone } from '../utils/formatters'

export function Badge({
  children,
  variant, // 'severity', 'status', 'tag', 'default'
  size = 'md', // 'sm', 'md'
  showDot = true,
  className = '',
}) {
  const text = String(children || '—')
  const t = tone(variant || text)

  return (
    <span className={`soc-badge soc-badge-${t} soc-badge-${size} ${className}`}>
      {showDot && <span className={`soc-badge-dot soc-badge-dot-${t}`} />}
      <span className="soc-badge-label">{text}</span>
    </span>
  )
}

export function StatusBadge({ status = 'new', size = 'md' }) {
  const s = String(status).toLowerCase()
  let t = 'neutral'
  let label = s

  if (s === 'new') {
    t = 'warning'
    label = 'New'
  } else if (s === 'investigating') {
    t = 'info'
    label = 'Investigating'
  } else if (s === 'contained') {
    t = 'success'
    label = 'Contained'
  } else if (s === 'closed') {
    t = 'neutral'
    label = 'Closed'
  }

  return (
    <span className={`status-pill status-pill-${t} status-pill-${size}`}>
      <span className="status-pill-dot" />
      <span>{label}</span>
    </span>
  )
}

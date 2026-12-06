export const human = (key = '') =>
  key.replaceAll('_', ' ').replace(/\b\w/g, (c) => c.toUpperCase())

export const formatResponseReason = (reason) =>
  (reason ?? '').replace(/^Analyst approved Gemini-suggested simulation \[/, 'Analyst approved AI-suggested simulation [')

export const compact = (value = 0) =>
  new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 }).format(Number(value) || 0)

export const formatNumber = (value = 0) =>
  new Intl.NumberFormat('en').format(Number(value) || 0)

export const time = (value) => {
  if (!value) return '—'
  try {
    const d = new Date(value)
    if (isNaN(d.getTime())) return String(value)
    return d.toLocaleString('en-US', {
      year: 'numeric',
      month: 'short',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false,
    })
  } catch {
    return String(value)
  }
}

export const timeAgo = (value) => {
  if (!value) return '—'
  try {
    const d = new Date(value)
    const now = new Date()
    const diffMs = now - d
    if (isNaN(diffMs)) return time(value)
    const diffSec = Math.floor(diffMs / 1000)
    if (diffSec < 60) return `${diffSec}s ago`
    const diffMin = Math.floor(diffSec / 60)
    if (diffMin < 60) return `${diffMin}m ago`
    const diffHours = Math.floor(diffMin / 60)
    if (diffHours < 24) return `${diffHours}h ago`
    const diffDays = Math.floor(diffHours / 24)
    if (diffDays < 30) return `${diffDays}d ago`
    return time(value)
  } catch {
    return time(value)
  }
}

export const tone = (value = '') => {
  const v = String(value).toLowerCase().trim()
  if (['critical', 'crit'].includes(v)) return 'critical'
  if (['high'].includes(v)) return 'high'
  if (['medium', 'med', 'warning'].includes(v)) return 'medium'
  if (['low', 'info', 'informational'].includes(v)) return 'low'
  if (['healthy', 'ok', 'contained', 'closed', 'benign', 'resolved'].includes(v)) return 'healthy'
  return 'neutral'
}

export const formatBytes = (bytes = 0) => {
  const n = Number(bytes)
  if (!n || n <= 0) return '0 B'
  const k = 1024
  const sizes = ['B', 'KB', 'MB', 'GB', 'TB']
  const i = Math.floor(Math.log(n) / Math.log(k))
  return `${(n / Math.pow(k, i)).toFixed(i === 0 ? 0 : 1)} ${sizes[i] || 'B'}`
}

export const shortId = (id = '', length = 14) => {
  if (!id) return '—'
  if (id.length <= length) return id
  return `${id.slice(0, length)}…`
}

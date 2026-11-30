import React from 'react'

export function RiskScore({ value = 0, size = 'table', showLabel = false }) {
  const score = Math.max(0, Math.min(100, Number(value) || 0))
  const level =
    score >= 80 ? 'critical' : score >= 60 ? 'high' : score >= 40 ? 'medium' : 'low'

  if (size === 'large') {
    return (
      <div className={`risk-gauge risk-gauge-lg risk-${level}`}>
        <div className="risk-gauge-val">
          <span className="risk-num">{score.toFixed(0)}</span>
          <span className="risk-max">/ 100</span>
        </div>
        <div className="risk-track">
          <div className={`risk-bar bg-${level}`} style={{ width: `${score}%` }} />
        </div>
        {showLabel && (
          <span className={`risk-caption text-${level}`}>
            {level.toUpperCase()} THREAT RISK
          </span>
        )}
      </div>
    )
  }

  return (
    <div className={`soc-risk soc-risk-${level}`} title={`Risk Score: ${score.toFixed(1)}/100`}>
      <span className="soc-risk-val">{score.toFixed(0)}</span>
      <div className="soc-risk-track">
        <span className={`soc-risk-fill fill-${level}`} style={{ width: `${score}%` }} />
      </div>
    </div>
  )
}

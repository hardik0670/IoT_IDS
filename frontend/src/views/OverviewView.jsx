import React, { useState } from 'react'
import {
  Flame,
  ShieldAlert,
  AlertTriangle,
  Activity,
  Server,
  Radio,
  Cpu,
  ChevronRight,
} from '../components/Icons'
import { Badge, StatusBadge } from '../components/Badge'
import { RiskScore } from '../components/RiskScore'
import { compact, formatNumber, time, shortId } from '../utils/formatters'

export function OverviewView({ data = {}, onOpenIncident, onNavigate }) {
  const metrics = data.metrics || {}
  const timeline = data.timeline || []
  const severity = data.severity || []
  const incidents = data.incidents || []

  const [hoveredPoint, setHoveredPoint] = useState(null)

  // Calculations for posture
  const criticalCount = metrics.critical || 0
  const openCount = metrics.open_incidents || 0
  const postureLevel = criticalCount > 0 ? 'critical' : openCount > 0 ? 'elevated' : metrics.events > 0 ? 'guarded' : 'unavailable'
  const postureSummary = {
    critical: `${formatNumber(criticalCount)} open critical ${criticalCount === 1 ? 'incident' : 'incidents'}`,
    elevated: `${formatNumber(openCount)} open ${openCount === 1 ? 'incident' : 'incidents'}`,
    guarded: 'No open incidents',
    unavailable: 'No network flows recorded',
  }

  const totalSeverityAlerts = severity.reduce((acc, s) => acc + (s.alerts || 0), 0)

  // Render SVG Sparkline / Timeline with hover tooltip
  const renderTimeline = () => {
    if (!timeline.length) {
      return <div className="chart-empty-state">No event activity timeline recorded</div>
    }

    const values = timeline.map((p) => Number(p.events) || 0)
    const peak = Math.max(...values)
    const maxVal = Math.max(peak, 1)
    const minVal = Math.min(...values, 0)
    const range = maxVal - minVal || 1
    const totalPoints = timeline.length

    const points = values.map((val, idx) => {
      const x = (idx / Math.max(totalPoints - 1, 1)) * 100
      const y = 88 - ((val - minVal) / range) * 76
      return { x, y, val, item: timeline[idx] }
    })

    const coordsStr = points.map((p) => `${p.x.toFixed(2)},${p.y.toFixed(2)}`).join(' ')
    const areaCoords = `0,95 ${coordsStr} 100,95`

    return (
      <div className="soc-chart-wrapper">
        <div className="chart-meta-row">
          <div className="chart-legend">
            <span className="legend-indicator" />
            <span className="legend-text">Flows per minute</span>
          </div>
          <div className="chart-peak-info font-mono">
            Peak: <strong>{peak.toLocaleString()} flows/min</strong>
          </div>
        </div>

        <div className="chart-svg-container">
          <svg
            viewBox="0 0 100 95"
            preserveAspectRatio="none"
            className="chart-svg"
            role="img"
            aria-label="Network flows per minute"
            onMouseLeave={() => setHoveredPoint(null)}
          >

            {/* Grid baseline lines */}
            <line x1="0" y1="20" x2="100" y2="20" stroke="var(--border-default)" strokeWidth="1" vectorEffect="non-scaling-stroke" />
            <line x1="0" y1="50" x2="100" y2="50" stroke="var(--border-default)" strokeWidth="1" vectorEffect="non-scaling-stroke" />
            <line x1="0" y1="80" x2="100" y2="80" stroke="var(--border-default)" strokeWidth="1" vectorEffect="non-scaling-stroke" />

            {/* Area fill */}
            <polygon points={areaCoords} fill="var(--accent-bg)" />

            {/* Main line */}
            <polyline
              points={coordsStr}
              fill="none"
              stroke="var(--accent-primary)"
              strokeWidth="2"
              vectorEffect="non-scaling-stroke"
            />

            {/* Invisible hover triggers */}
            {points.map((pt, idx) => (
              <circle
                key={idx}
                cx={pt.x}
                cy={pt.y}
                r="3"
                className="chart-hover-dot"
                onMouseEnter={() => setHoveredPoint(pt)}
              />
            ))}

            {(hoveredPoint || points.length === 1) && (
              <circle
                cx={(hoveredPoint || points[0]).x}
                cy={(hoveredPoint || points[0]).y}
                r="2.8"
                fill="var(--accent-primary)"
                stroke="var(--bg-surface)"
                strokeWidth="0.75"
              />
            )}
          </svg>

          {hoveredPoint && (
            <div
              className="chart-tooltip font-mono"
              style={{
                left: `${Math.min(92, Math.max(8, hoveredPoint.x))}%`,
              }}
            >
              <div className="tooltip-val">{hoveredPoint.val.toLocaleString()} flows</div>
              <div className="tooltip-time">{time(hoveredPoint.item.minute)}</div>
            </div>
          )}
        </div>

        <div className="chart-x-axis">
          <span>{time(timeline[0]?.minute)}</span>
          <span>{time(timeline[timeline.length - 1]?.minute)}</span>
        </div>
      </div>
    )
  }

  return (
    <div className="overview-page">
      <div className="view-header">
        <div>
          <h1 className="view-title">Overview</h1>
          <p className="view-subtitle">Monitor network activity, incident risk, and detector performance.</p>
        </div>
      </div>
      <section className={`posture-banner posture-${postureLevel}`}>
        <div className="posture-left">
          <span className="posture-tag">Network posture</span>
          <h2 className="posture-headline">{postureSummary[postureLevel]}</h2>
          <p className="posture-desc">{formatNumber(metrics.assets)} recorded assets</p>
        </div>

        <div className="posture-right">
          <div className="posture-metric-card">
            <span className="metric-label">Critical share</span>
            <span className="metric-val font-mono text-critical">
              {openCount > 0 ? `${((criticalCount / openCount) * 100).toFixed(0)}%` : '0%'}
            </span>
            <span className="metric-sub">of open cases</span>
          </div>

          <button
            type="button"
            className="btn btn-posture-action"
            onClick={() => onNavigate?.('incidents')}
          >
            <span>View incident queue</span>
            <ChevronRight size={14} />
          </button>
        </div>
      </section>

      <section className="kpi-grid">
        <button type="button" className="kpi-card" onClick={() => onNavigate?.('events')}>
          <div className="kpi-header">
            <span className="kpi-title">Network flows</span>
            <Radio size={14} className="text-healthy" />
          </div>
          <div className="kpi-body">
            <strong className="kpi-number font-mono">{formatNumber(metrics.events)}</strong>
            <span className="kpi-caption">Normalized network flows</span>
          </div>
        </button>

        <button type="button" className="kpi-card" onClick={() => onNavigate?.('alerts')}>
          <div className="kpi-header">
            <span className="kpi-title">Security alerts</span>
            <AlertTriangle size={14} className="text-warning" />
          </div>
          <div className="kpi-body">
            <strong className="kpi-number font-mono text-warning">
              {formatNumber(metrics.alerts)}
            </strong>
            <span className="kpi-caption">Detector findings generated</span>
          </div>
        </button>

        <button type="button" className="kpi-card" onClick={() => onNavigate?.('incidents')}>
          <div className="kpi-header">
            <span className="kpi-title">Open incidents</span>
            <Flame size={14} className="text-critical" />
          </div>
          <div className="kpi-body">
            <strong className="kpi-number font-mono text-critical">
              {formatNumber(metrics.open_incidents)}
            </strong>
            <span className="kpi-caption">Correlated threat clusters</span>
          </div>
        </button>

        <button type="button" className="kpi-card" onClick={() => onNavigate?.('incidents')}>
          <div className="kpi-header">
            <span className="kpi-title">Open critical incidents</span>
            <ShieldAlert size={14} className="text-critical" />
          </div>
          <div className="kpi-body">
            <strong className="kpi-number font-mono text-critical">
              {formatNumber(metrics.critical)}
            </strong>
            <span className="kpi-caption">Critical severity</span>
          </div>
        </button>

        <button type="button" className="kpi-card" onClick={() => onNavigate?.('assets')}>
          <div className="kpi-header">
            <span className="kpi-title">Monitored assets</span>
            <Server size={14} className="text-info" />
          </div>
          <div className="kpi-body">
            <strong className="kpi-number font-mono">{formatNumber(metrics.assets)}</strong>
            <span className="kpi-caption">Known IoT lab endpoints</span>
          </div>
        </button>

        <button type="button" className="kpi-card" onClick={() => onNavigate?.('model-health')}>
          <div className="kpi-header">
            <span className="kpi-title">Classifier F1</span>
            <Cpu size={14} className="text-healthy" />
          </div>
          <div className="kpi-body">
            <strong className="kpi-number font-mono text-healthy">{Number.isFinite(data.model_metrics?.f1) ? `${(data.model_metrics.f1 * 100).toFixed(2)}%` : 'Unavailable'}</strong>
            <span className="kpi-caption">Saved classifier validation</span>
          </div>
        </button>
      </section>

      <section className="overview-split-section">
        {/* Left: Activity Timeline */}
        <article className="soc-panel timeline-panel">
          <div className="panel-header">
            <div className="panel-title-group">
              <Activity size={15} className="text-warning" />
              <h3>Network activity</h3>
            </div>
            <span className="panel-note font-mono">{timeline.length} minute samples</span>
          </div>
          <div className="panel-body">{renderTimeline()}</div>
        </article>

        {/* Right: Severity Distribution */}
        <article className="soc-panel severity-panel">
          <div className="panel-header">
            <div className="panel-title-group">
              <ShieldAlert size={15} className="text-warning" />
              <h3>Alerts by severity</h3>
            </div>
            <span className="panel-note font-mono">{compact(metrics.alerts)} Total</span>
          </div>
          <div className="panel-body severity-body">
            {!severity.length && <div className="chart-empty-state">No alerts recorded</div>}
            {severity.map((item) => {
              const count = item.alerts || 0
              const percent = totalSeverityAlerts > 0 ? (count / totalSeverityAlerts) * 100 : 0

              return (
                <div key={item.severity} className="severity-bar-item">
                  <div className="severity-item-top">
                    <Badge variant={item.severity} size="sm">
                      {item.severity}
                    </Badge>
                    <div className="severity-counts font-mono">
                      <strong>{formatNumber(count)}</strong>
                      <span className="text-tertiary">({percent.toFixed(1)}%)</span>
                    </div>
                  </div>
                  <div className="severity-track">
                    <div
                      className={`severity-fill fill-${item.severity}`}
                      style={{ width: `${percent}%` }}
                    />
                  </div>
                </div>
              )
            })}

          </div>
        </article>
      </section>

      <section className="soc-panel priority-incidents-panel">
        <div className="panel-header">
          <div className="panel-title-group">
            <Flame size={15} className="text-critical" />
            <h3>Highest-risk incidents</h3>
          </div>
          <button
            type="button"
            className="btn btn-subtle-link"
            onClick={() => onNavigate?.('incidents')}
          >
            <span>View incident queue</span>
            <ChevronRight size={13} />
          </button>
        </div>

        <div className="table-responsive">
          <table className="soc-table">
            <thead>
              <tr>
                <th>Severity</th>
                <th>Incident ID</th>
                <th>Incident</th>
                <th>Target Asset</th>
                <th>Source IP</th>
                <th>Risk Score</th>
                <th>Alerts</th>
                <th>Status</th>
                <th>Last Seen</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {incidents.slice(0, 8).map((inc) => (
                <tr
                  key={inc.incident_id}
                  className="clickable"
                  onClick={() => onOpenIncident?.(inc.incident_id)}
                >
                  <td>
                    <Badge variant={inc.severity} size="sm">
                      {inc.severity}
                    </Badge>
                  </td>
                  <td className="font-mono text-secondary">
                    {shortId(inc.incident_id, 16)}
                  </td>
                  <td>
                    <div className="table-main-text">{inc.title}</div>
                  </td>
                  <td>
                    <span className="font-mono">{inc.asset_name || '—'}</span>
                  </td>
                  <td>
                    <span className="font-mono">{inc.primary_src_ip || '—'}</span>
                  </td>
                  <td>
                    <RiskScore value={inc.risk_score} />
                  </td>
                  <td className="font-mono">{inc.alert_count}</td>
                  <td>
                    <StatusBadge status={inc.status} size="sm" />
                  </td>
                  <td className="font-mono text-tertiary">{time(inc.updated_at)}</td>
                  <td>
                    <button
                      type="button"
                      className="btn-table-action"
                      onClick={(e) => {
                        e.stopPropagation()
                        onOpenIncident?.(inc.incident_id)
                      }}
                    >
                      Investigate
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}

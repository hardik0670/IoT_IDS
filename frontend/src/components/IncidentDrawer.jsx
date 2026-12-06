import React, { useCallback, useEffect, useState } from 'react'
import {
  X,
  Flame,
  ShieldAlert,
  Server,
  Activity,
  CheckCircle2,
  AlertTriangle,
  Clock,
  Copy,
  Check,
  RefreshCw,
  Lock,
  Layers,
  FileText,
  User,
  Radio,
} from './Icons'
import { Badge, StatusBadge } from './Badge'
import { RiskScore } from './RiskScore'
import { getMitreInfo } from '../utils/mitre'
import { formatResponseReason, time, shortId } from '../utils/formatters'

const ACTION_DEFINITIONS = [
  {
    type: 'ISOLATE_DEVICE',
    label: 'Simulate Isolation',
    icon: Lock,
    danger: true,
    desc: 'Quarantine device at gateway switch port',
    recommendedMinScore: 80,
  },
  {
    type: 'BLOCK_SOURCE_IP',
    label: 'Block Source IP',
    icon: ShieldAlert,
    danger: false,
    desc: 'Add attacker IP to perimeter firewall drop rule',
    recommendedMinScore: 60,
  },
  {
    type: 'RESTRICT_NETWORK',
    label: 'Restrict Network',
    icon: Radio,
    danger: false,
    desc: 'Throttle bandwidth & restrict to DNS/NTP only',
    recommendedMinScore: 50,
  },
  {
    type: 'INVESTIGATE_DEVICE',
    label: 'Investigate Device',
    icon: Activity,
    danger: false,
    desc: 'Trigger deep memory & flow telemetry capture',
    recommendedMinScore: 40,
  },
  {
    type: 'CREATE_ANALYST_TICKET',
    label: 'Escalate Case',
    icon: FileText,
    danger: false,
    desc: 'Generate incident ticket for Tier 3 forensics',
    recommendedMinScore: 30,
  },
  {
    type: 'MONITOR_DEVICE',
    label: 'Monitor Device',
    icon: Clock,
    danger: false,
    desc: 'Place device in high-frequency monitoring watchlist',
    recommendedMinScore: 0,
  },
]

export function IncidentDrawer({ id, deviceFeed, onClose, onRefresh }) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [actionSuccess, setActionSuccess] = useState('')
  const [copiedField, setCopiedField] = useState('')
  const [selectedAlert, setSelectedAlert] = useState(null)
  const [customReason, setCustomReason] = useState('')
  const [mitigation, setMitigation] = useState(null)
  const [requestingMitigation, setRequestingMitigation] = useState(false)
  const [mitigationError, setMitigationError] = useState('')
  const [showBriefing, setShowBriefing] = useState(false)
  const [activeTab, setActiveTab] = useState('triage') // 'triage', 'evidence', 'history'

  const loadData = useCallback(async () => {
    if (!id) return
    setLoading(true)
    setError('')
    try {
      const res = await fetch(`/api/incidents/${id}`)
      const body = await res.json()
      if (!res.ok) throw new Error(body.detail || 'Failed to load incident details')
      setData(body)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [id])

  useEffect(() => {
    loadData()
  }, [loadData])

  const copyToClipboard = (text, fieldName) => {
    navigator.clipboard.writeText(text)
    setCopiedField(fieldName)
    setTimeout(() => setCopiedField(''), 2000)
  }

  const handleStatusChange = async (newStatus) => {
    setBusy(true)
    setError('')
    try {
      const res = await fetch(`/api/incidents/${id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: newStatus }),
      })
      if (!res.ok) {
        const body = await res.json().catch(() => ({}))
        throw new Error(body.detail || 'Failed to update status')
      }
      await loadData()
      onRefresh?.()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const handleSimulateAction = async (actionType) => {
    setBusy(true)
    setError('')
    setActionSuccess('')
    try {
      const reason =
        customReason.trim() ||
        (mitigation?.source === 'gemini' && mitigation.action_type === actionType
          ? `Analyst approved AI-suggested simulation [${actionType}]`
          : `Approved simulated response [${actionType}] from Tier 2 SOC Analyst`)
      const res = await fetch(`/api/incidents/${id}/responses`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          action_type: actionType,
          actor: 'Analyst OP-941',
          reason,
        }),
      })
      const body = await res.json()
      if (!res.ok) throw new Error(body.detail || 'Action simulation failed')

      setActionSuccess(`Successfully simulated action: ${actionType}`)
      setCustomReason('')
      await loadData()
      onRefresh?.()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const requestMitigation = async () => {
    setRequestingMitigation(true)
    setMitigation(null)
    setMitigationError('')
    try {
      const res = await fetch(`/api/incidents/${id}/mitigation-suggestion`, { method: 'POST' })
      const body = await res.json().catch(() => ({}))
      if (!res.ok) throw new Error(body.detail || 'Could not load a mitigation suggestion.')
      setMitigation(body)
    } catch (err) {
      setMitigationError(err.message)
    } finally {
      setRequestingMitigation(false)
    }
  }

  const changeProduct = async (product, operation) => {
    setBusy(true)
    setError('')
    setActionSuccess('')
    try {
      const response = await fetch(`/api/incidents/${id}/product-controls`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ product, operation }),
      })
      const body = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(body.detail || 'Could not confirm the action with GoGrab.')
      setActionSuccess(`${product} sales ${body.paused ? 'paused' : 'restored'} on GoGrab.`)
      setMitigation(null)
      await loadData()
      onRefresh?.()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const incident = data?.incident
  const alerts = data?.alerts || []
  const actions = data?.actions || []
  const products = data?.payment_products || []
  const mitre = incident ? getMitreInfo(incident.title) : null

  return (
    <div className="drawer-overlay" onClick={onClose}>
      <aside className="investigation-drawer" role="dialog" aria-label="Incident investigation" onClick={(e) => e.stopPropagation()}>
        {/* Drawer Header */}
        <div className="drawer-header">
          <div className="drawer-header-left">
            <div className="drawer-breadcrumbs">
              <span className="crumb-root">Incidents</span>
              <span className="crumb-sep">/</span>
              <button
                type="button"
                className="crumb-id font-mono"
                onClick={() => copyToClipboard(id, 'id')}
                title="Click to copy full ID"
              >
                {shortId(id, 24)}
                {copiedField === 'id' ? <Check size={12} className="text-healthy" /> : <Copy size={12} />}
              </button>
            </div>
            {incident && (
              <h2 className="drawer-title">{incident.title}</h2>
            )}
          </div>

          <button
            type="button"
            className="drawer-close-btn"
            onClick={onClose}
            aria-label="Close investigation drawer"
          >
            <X size={18} />
          </button>
        </div>

        {loading ? (
          <div className="drawer-loading-state">
            <RefreshCw size={24} className="spin text-info" />
            <span>Loading incident details…</span>
          </div>
        ) : !incident ? (
          <div className="drawer-error-state">
            <AlertTriangle size={24} className="text-critical" />
            <span>{error || 'Incident details could not be retrieved.'}</span>
          </div>
        ) : (
          <div className="drawer-scroll-body">
            {error && (
              <div className="alert-box alert-box-critical">
                <AlertTriangle size={15} />
                <span>{error}</span>
              </div>
            )}

            {actionSuccess && (
              <div className="alert-box alert-box-success">
                <CheckCircle2 size={15} />
                <span>{actionSuccess}</span>
              </div>
            )}

            {/* Quick Status & Triage Bar */}
            <div className="triage-status-bar">
              <div className="status-selector-wrap">
                <label className="field-label" htmlFor="incident-status">Investigation status</label>
                <select
                  id="incident-status"
                  className="status-select"
                  value={incident.status}
                  disabled={busy}
                  onChange={(e) => handleStatusChange(e.target.value)}
                >
                  <option value="new">New</option>
                  <option value="investigating">Investigating</option>
                  <option value="contained">Contained</option>
                  <option value="closed">Closed</option>
                </select>
              </div>

              <div className="severity-risk-kpi">
                <div className="kpi-mini">
                  <span className="field-label">Severity</span>
                  <Badge variant={incident.severity} size="md">
                    {incident.severity}
                  </Badge>
                </div>

                <div className="kpi-mini">
                  <span className="field-label">Risk score</span>
                  <div className="risk-score-display">
                    <span className="score-val font-mono text-critical">
                      {Number(incident.risk_score).toFixed(0)}
                    </span>
                    <span className="score-scale">/100</span>
                  </div>
                </div>
              </div>
            </div>

            {/* Navigation Tabs */}
            <div className="drawer-tab-bar">
              <button
                type="button"
                className={`drawer-tab-btn ${activeTab === 'triage' ? 'active' : ''}`}
                onClick={() => setActiveTab('triage')}
              >
                <span>Investigation & Response</span>
              </button>
              <button
                type="button"
                className={`drawer-tab-btn ${activeTab === 'evidence' ? 'active' : ''}`}
                onClick={() => setActiveTab('evidence')}
              >
                <span>Correlated Alerts ({alerts.length})</span>
              </button>
              <button
                type="button"
                className={`drawer-tab-btn ${activeTab === 'history' ? 'active' : ''}`}
                onClick={() => setActiveTab('history')}
              >
                <span>Response Audit Log ({actions.length})</span>
              </button>
            </div>

            {activeTab === 'triage' && (
              <div className="tab-pane">
                {/* Incident Narrative */}
                <div className="drawer-card">
                  <div className="card-sub-header">
                    <Flame size={14} className="text-critical" />
                    <span>Incident summary</span>
                  </div>
                  <p className="incident-summary-text">{incident.summary}</p>

                  <div className="mitigation-suggestion">
                    <button
                      type="button"
                      className="btn btn-secondary"
                      disabled={requestingMitigation}
                      onClick={() => {
                        setShowBriefing(true)
                        requestMitigation()
                      }}
                    >
                      {showBriefing && requestingMitigation ? 'Preparing briefing…' : 'Generate incident briefing'}
                    </button>
                    {showBriefing && mitigationError && <p className="text-critical" role="alert">{mitigationError}</p>}
                    {showBriefing && mitigation?.briefing && (
                      <div role="status">
                        <strong>{mitigation.source === 'gemini' ? 'AI incident briefing' : 'Incident briefing'}</strong>
                        <p className="mitigation-explanation">{mitigation.briefing}</p>
                      </div>
                    )}
                  </div>

                  {/* MITRE ATT&CK Matrix Tagging */}
                  {mitre && (
                    <div className="mitre-strip">
                      <div className="mitre-tag">
                        <span className="mitre-lbl">MITRE tactic</span>
                        <span className="mitre-val">{mitre.tactic} ({mitre.tacticId})</span>
                      </div>
                      <div className="mitre-tag">
                        <span className="mitre-lbl">Technique</span>
                        <span className="mitre-val font-mono">{mitre.technique} ({mitre.techniqueId})</span>
                      </div>
                    </div>
                  )}
                </div>

                {/* Target Asset and network context */}
                <div className="drawer-card">
                  <div className="card-sub-header">
                    <Server size={14} className="text-info" />
                    <span>Asset and network context</span>
                  </div>
                  <div className="context-grid">
                    <div className="context-field">
                      <span className="ctx-label">Target asset</span>
                      <span className="ctx-value">{incident.asset_name || incident.asset_id || 'Unknown asset'}</span>
                    </div>
                    <div className="context-field">
                      <span className="ctx-label">Device type</span>
                      <span className="ctx-value">{incident.asset_type || 'IoT Gateway / Node'}</span>
                    </div>
                    <div className="context-field">
                      <span className="ctx-label">Source IP</span>
                      <div className="ctx-ip-wrap">
                        <span className="ctx-value font-mono text-warning">
                          {incident.primary_src_ip || '—'}
                        </span>
                        {incident.primary_src_ip && (
                          <button
                            type="button"
                            className="btn-icon-subtle"
                            onClick={() => copyToClipboard(incident.primary_src_ip, 'ip')}
                            title="Copy IP address"
                          >
                            {copiedField === 'ip' ? <Check size={12} className="text-healthy" /> : <Copy size={12} />}
                          </button>
                        )}
                      </div>
                    </div>
                    <div className="context-field">
                      <span className="ctx-label">Zone or site</span>
                      <span className="ctx-value">{incident.site || 'Unknown'}</span>
                    </div>
                    <div className="context-field">
                      <span className="ctx-label">Related alerts</span>
                      <span className="ctx-value font-mono">{incident.alert_count}</span>
                    </div>
                    <div className="context-field">
                      <span className="ctx-label">Last seen</span>
                      <span className="ctx-value font-mono">{time(incident.updated_at)}</span>
                    </div>
                  </div>
                </div>

                {/* Response Action Workbench */}
                <div className="drawer-card highlight-card">
                  <div className="card-sub-header">
                    <ShieldAlert size={14} className="text-warning" />
                    <span>Response</span>
                  </div>
                  <p className="workbench-hint">
                    The six general response options run in simulation mode.
                  </p>

                  <div className="mitigation-suggestion">
                    <button
                      type="button"
                      className="btn btn-secondary"
                      onClick={requestMitigation}
                      disabled={busy || requestingMitigation}
                    >
                      {requestingMitigation ? 'Requesting suggestion…' : 'Suggest mitigation'}
                    </button>
                    {mitigationError && <p className="text-critical" role="alert">{mitigationError}</p>}
                    {mitigation && (
                      <div role="status">
                        <strong>{mitigation.source === 'gemini' ? 'AI suggestion' : 'Rule-based suggestion'}</strong>
                        {mitigation.detail && <p>{mitigation.detail}</p>}
                        <p className="mitigation-explanation">
                          {mitigation.explanation.replace(/\bGemini(?:-[0-9][\w.-]*)?\b/gi, 'AI')}
                        </p>
                        {mitigation.verification && <p>{mitigation.verification}</p>}
                      </div>
                    )}
                  </div>

                  {products.length > 0 && (
                    <div className="drawer-card">
                      <div className="card-sub-header">
                        <Lock size={14} className="text-warning" />
                        <span>GoGrab product sales</span>
                      </div>
                      <p className="workbench-hint">
                        {deviceFeed?.automatic_product_pause
                          ? 'Two separate payment mismatches pause sales until you restore them.'
                          : 'Products have unlimited stock. Pause or restore sales here.'}
                      </p>
                      {products.map((product) => {
                        const paused = deviceFeed?.product_controls?.[product]
                        const available = deviceFeed?.state === 'connected' && typeof paused === 'boolean'
                        const suggested = available && !paused && mitigation?.action_type === 'PAUSE_PRODUCT_SALES'
                        return (
                          <div key={product} className="product-response-row">
                            <div>
                              <strong>{product}</strong>
                              <p>{available ? (paused ? 'Sales paused' : 'Sales enabled') : 'Device control unavailable'}</p>
                            </div>
                            <button
                              type="button"
                              className={`btn ${suggested ? 'btn-primary' : 'btn-secondary'}`}
                              disabled={busy || !available}
                              onClick={() => changeProduct(product, paused ? 'restore' : 'pause')}
                            >
                              {paused ? 'Restore sales' : 'Pause sales'}
                              {suggested && ' · Suggested'}
                            </button>
                          </div>
                        )
                      })}
                    </div>
                  )}

                  <div className="response-reason-input-wrap">
                    <input
                      type="text"
                      className="input-reason"
                      placeholder="Reason or ticket reference (optional)"
                      value={customReason}
                      onChange={(e) => setCustomReason(e.target.value)}
                      disabled={busy}
                    />
                  </div>

                  <div className="action-buttons-grid">
                    {ACTION_DEFINITIONS.map((action) => {
                      const isSuggested = mitigation?.action_type === action.type
                      const isRecommended = isSuggested || (
                        !mitigation && incident.risk_score >= action.recommendedMinScore &&
                        action.recommendedMinScore >= 60
                      )

                      const ActionIcon = action.icon

                      return (
                        <button
                          key={action.type}
                          type="button"
                          className={`action-btn ${action.danger ? 'action-btn-danger' : 'action-btn-neutral'} ${isRecommended ? 'recommended' : ''}`}
                          disabled={busy}
                          onClick={() => handleSimulateAction(action.type)}
                          title={action.desc}
                        >
                          <div className="action-btn-top">
                            <ActionIcon size={14} />
                            <span className="action-btn-label">{action.label}</span>
                            {isRecommended && (
                              <span className="rec-badge">{isSuggested ? 'Suggested' : 'Recommended'}</span>
                            )}
                          </div>
                          <span className="action-btn-desc">{action.desc}</span>
                        </button>
                      )
                    })}
                  </div>
                </div>
              </div>
            )}

            {activeTab === 'evidence' && (
              <div className="tab-pane">
                <div className="drawer-card">
                  <div className="card-sub-header">
                    <Activity size={14} className="text-info" />
                    <span>Correlated Alert Evidence ({alerts.length})</span>
                  </div>
                  <div className="drawer-table-wrap">
                    <table className="soc-table">
                      <thead>
                        <tr>
                          <th>Severity</th>
                          <th>Detector</th>
                          <th>Risk</th>
                          <th>Explanation</th>
                          <th>Timestamp</th>
                        </tr>
                      </thead>
                      <tbody>
                        {alerts.map((al, idx) => (
                          <tr
                            key={al.alert_id || idx}
                            className="clickable"
                            onClick={() => setSelectedAlert(selectedAlert?.alert_id === al.alert_id ? null : al)}
                          >
                            <td>
                              <Badge variant={al.severity} size="sm">
                                {al.severity}
                              </Badge>
                            </td>
                            <td>
                              <div className="table-main-text">{al.detector_name}</div>
                              <div className="table-sub-text">{al.detector_type}</div>
                            </td>
                            <td className="font-mono">
                              <RiskScore value={al.risk_score} />
                            </td>
                            <td>
                              <span className="text-secondary" title={al.explanation}>
                                {al.explanation}
                              </span>
                            </td>
                            <td className="font-mono text-tertiary">{time(al.timestamp)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  {selectedAlert && (
                    <div className="evidence-detail-panel">
                      <div className="evidence-header">
                        <span className="evidence-title">ALERT PAYLOAD · {selectedAlert.alert_id}</span>
                        <button
                          type="button"
                          className="btn-icon-subtle"
                          onClick={() => setSelectedAlert(null)}
                        >
                          <X size={12} />
                        </button>
                      </div>
                      <pre className="evidence-pre">
                        {JSON.stringify(selectedAlert, null, 2)}
                      </pre>
                    </div>
                  )}
                </div>
              </div>
            )}

            {activeTab === 'history' && (
              <div className="tab-pane">
                <div className="drawer-card">
                  <div className="card-sub-header">
                    <FileText size={14} className="text-healthy" />
                    <span>Response Mitigation Audit Trail</span>
                  </div>

                  {actions.length === 0 ? (
                    <div className="empty-history-state">
                      <span>No responses recorded for this incident yet.</span>
                      <small>Execute a response action from the Investigation tab to test containment.</small>
                    </div>
                  ) : (
                    <div className="history-timeline">
                      {actions.map((act) => (
                        <div key={act.action_id} className="history-entry">
                          <div className="history-bullet" />
                          <div className="history-content">
                            <div className="history-head">
                              <span className="history-action-badge">{act.action_type}</span>
                              <span className="history-time font-mono">{time(act.requested_at)}</span>
                            </div>
                            <div className="history-meta">
                              <span>Actor: <strong>{act.actor || 'Analyst'}</strong></span>
                              <span>Mode: <em>{act.mode || 'simulated'}</em></span>
                            </div>
                            <p className="history-reason">"{formatResponseReason(act.reason)}"</p>
                            <div className="history-result font-mono">{act.result}</div>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        )}
      </aside>
    </div>
  )
}

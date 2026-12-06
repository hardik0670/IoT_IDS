import React, { useMemo, useState } from 'react'
import {
  AlertTriangle,
  Search,
  Filter,
  X,
  Cpu,
  Layers,
  Copy,
  Check,
  Eye,
  Activity,
  FileText,
} from '../components/Icons'
import { Badge, StatusBadge } from '../components/Badge'
import { RiskScore } from '../components/RiskScore'
import { Pagination } from '../components/Pagination'
import { time, shortId, formatNumber } from '../utils/formatters'

export function AlertsView({ alerts = [] }) {
  const [search, setSearch] = useState('')
  const [severityFilter, setSeverityFilter] = useState('all')
  const [detectorTypeFilter, setDetectorTypeFilter] = useState('all') // 'all', 'classifier', 'anomaly', 'rule'
  const [currentPage, setCurrentPage] = useState(1)
  const [pageSize, setPageSize] = useState(25)
  const [selectedAlert, setSelectedAlert] = useState(null)
  const [copiedId, setCopiedId] = useState('')

  // Compute detector type counts
  const detectorTypeCounts = useMemo(() => {
    const counts = { all: alerts.length, classifier: 0, anomaly: 0, rule: 0 }
    for (const al of alerts) {
      const dt = String(al.detector_type || '').toLowerCase()
      if (counts[dt] !== undefined) counts[dt]++
    }
    return counts
  }, [alerts])

  // Filter alerts
  const filtered = useMemo(() => {
    return alerts.filter((row) => {
      if (severityFilter !== 'all' && String(row.severity || '').toLowerCase() !== severityFilter) {
        return false
      }
      if (detectorTypeFilter !== 'all' && String(row.detector_type || '').toLowerCase() !== detectorTypeFilter) {
        return false
      }
      if (search.trim()) {
        const q = search.toLowerCase()
        const matchesName = row.detector_name?.toLowerCase().includes(q)
        const matchesExplanation = row.explanation?.toLowerCase().includes(q)
        const matchesAsset = row.asset_name?.toLowerCase().includes(q)
        const matchesIp = row.src_ip?.toLowerCase().includes(q)
        const matchesId = row.alert_id?.toLowerCase().includes(q)
        if (!matchesName && !matchesExplanation && !matchesAsset && !matchesIp && !matchesId) return false
      }
      return true
    })
  }, [alerts, severityFilter, detectorTypeFilter, search])

  // Paginated slice
  const paginatedRows = useMemo(() => {
    const start = (currentPage - 1) * pageSize
    return filtered.slice(start, start + pageSize)
  }, [filtered, currentPage, pageSize])

  const copyId = (e, id) => {
    e.stopPropagation()
    navigator.clipboard.writeText(id)
    setCopiedId(id)
    setTimeout(() => setCopiedId(''), 1800)
  }

  const hasActiveFilters = severityFilter !== 'all' || detectorTypeFilter !== 'all' || search.trim() !== ''

  const clearAllFilters = () => {
    setSeverityFilter('all')
    setDetectorTypeFilter('all')
    setSearch('')
    setCurrentPage(1)
  }

  return (
    <div className="workspace-view">
      {/* View Header */}
      <div className="view-header">
        <div className="view-title-wrap">
          <h1 className="view-title">Alerts</h1>
          <p className="view-subtitle">Review findings from detection rules and machine learning models.</p>
        </div>

        <div className="view-header-stats">
          <div className="header-stat-box">
            <span className="stat-num text-warning">{formatNumber(alerts.length)}</span>
            <span className="stat-sub">Detected signals</span>
          </div>
          <div className="header-stat-box">
            <span className="stat-num text-info">{formatNumber(detectorTypeCounts.classifier)}</span>
            <span className="stat-sub">Ml classified</span>
          </div>
          <div className="header-stat-box">
            <span className="stat-num text-healthy">{formatNumber(detectorTypeCounts.anomaly)}</span>
            <span className="stat-sub">Anomalies</span>
          </div>
        </div>
      </div>

      {/* Filter and Control Bar */}
      <div className="filter-toolbar">
        <div className="search-input-wrap">
          <Search size={14} className="text-muted" />
          <input
            type="text"
            className="search-input"
            placeholder="Search by detector, payload, IP, or asset"
            aria-label="Search alerts"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value)
              setCurrentPage(1)
            }}
          />
          {search && (
            <button
              type="button"
              className="btn-clear-search"
              aria-label="Clear search"
              onClick={() => setSearch('')}
            >
              <X size={12} />
            </button>
          )}
        </div>

        {/* Severity Filter */}
        <div className="filter-group">
          <span className="filter-group-label">Severity</span>
          {['all', 'critical', 'high', 'medium'].map((sev) => (
            <button
              key={sev}
              type="button"
              className={`filter-pill filter-pill-${sev} ${severityFilter === sev ? 'active' : ''}`}
              onClick={() => {
                setSeverityFilter(sev)
                setCurrentPage(1)
              }}
            >
              <span>{sev.toUpperCase()}</span>
            </button>
          ))}
        </div>

        {/* Detector Type Filter */}
        <div className="filter-group">
          <span className="filter-group-label">Detector type</span>
          <select
            className="filter-select"
            aria-label="Detector type"
            value={detectorTypeFilter}
            onChange={(e) => {
              setDetectorTypeFilter(e.target.value)
              setCurrentPage(1)
            }}
          >
            <option value="all">All Detectors ({alerts.length})</option>
            <option value="classifier">ML Classifier ({detectorTypeCounts.classifier})</option>
            <option value="anomaly">Isolation Forest ({detectorTypeCounts.anomaly})</option>
            <option value="rule">Rule Engine ({detectorTypeCounts.rule})</option>
          </select>
        </div>

        {hasActiveFilters && (
          <button
            type="button"
            className="btn btn-secondary btn-clear-filters"
            onClick={clearAllFilters}
          >
            <X size={12} />
            <span>Clear Filters</span>
          </button>
        )}
      </div>

      {/* Table Panel */}
      <div className="soc-panel table-panel">
        <div className="table-header-bar">
          <div className="table-meta-summary">
            <strong>{filtered.length.toLocaleString()}</strong> alerts
          </div>
        </div>

        {filtered.length === 0 ? (
          <div className="table-empty-state">
            <AlertTriangle size={28} className="text-muted" />
            <h3>No alerts match your filter criteria</h3>
            <p>Try resetting detector type or severity filters.</p>
            {hasActiveFilters && (
              <button type="button" className="btn btn-secondary mt-2" onClick={clearAllFilters}>
                Reset all filters
              </button>
            )}
          </div>
        ) : (
          <div className="table-responsive">
            <table className="soc-table">
              <thead>
                <tr>
                  <th style={{ width: '85px' }}>Severity</th>
                  <th style={{ width: '130px' }}>Risk Score</th>
                  <th>Detector Engine</th>
                  <th>Target Asset</th>
                  <th>Source IP</th>
                  <th>Explanation & Evidence Summary</th>
                  <th style={{ width: '90px' }}>Status</th>
                  <th>Observed Timestamp</th>
                  <th style={{ width: '80px' }}>Details</th>
                </tr>
              </thead>
              <tbody>
                {paginatedRows.map((al, idx) => (
                  <tr
                    key={al.alert_id || idx}
                    className="clickable"
                    onClick={() => setSelectedAlert(al)}
                  >
                    <td>
                      <Badge variant={al.severity} size="sm">
                        {al.severity}
                      </Badge>
                    </td>

                    <td>
                      <RiskScore value={al.risk_score} />
                    </td>

                    <td>
                      <div className="table-main-text">{al.detector_name}</div>
                      <div className="table-sub-text">{al.detector_type}</div>
                    </td>

                    <td>
                      <span className="font-mono">{al.asset_name || al.asset_id || 'Unknown asset'}</span>
                    </td>

                    <td>
                      <span className="font-mono text-warning font-semibold">
                        {al.src_ip || '—'}
                      </span>
                    </td>

                    <td>
                      <span className="text-secondary" title={al.explanation}>
                        {al.explanation || 'Anomaly observed across feature distribution'}
                      </span>
                    </td>

                    <td>
                      <StatusBadge status={al.status} size="sm" />
                    </td>

                    <td className="font-mono text-tertiary">{time(al.timestamp)}</td>

                    <td>
                      <button
                        type="button"
                        className="btn-icon-subtle"
                        onClick={(e) => {
                          e.stopPropagation()
                          setSelectedAlert(al)
                        }}
                        title="View raw alert payload"
                      >
                        <Eye size={13} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <Pagination
          total={filtered.length}
          page={currentPage}
          pageSize={pageSize}
          onPageChange={setCurrentPage}
          onPageSizeChange={setPageSize}
        />
      </div>

      {/* Alert Detail Modal */}
      {selectedAlert && (
        <div className="modal-backdrop" onClick={() => setSelectedAlert(null)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <div className="modal-title-wrap">
                <AlertTriangle size={18} className="text-warning" />
                <div>
                  <h3>Alert Forensic Inspector</h3>
                  <p className="font-mono text-secondary">{selectedAlert.alert_id}</p>
                </div>
              </div>
              <button
                type="button"
                className="modal-close-btn"
                onClick={() => setSelectedAlert(null)}
              >
                <X size={16} />
              </button>
            </div>

            <div className="modal-body">
              <div className="triage-status-bar mb-3">
                <div className="kpi-mini">
                  <span className="field-label">Severity</span>
                  <Badge variant={selectedAlert.severity} size="md">
                    {selectedAlert.severity}
                  </Badge>
                </div>
                <div className="kpi-mini">
                  <span className="field-label">Detector type</span>
                  <span className="font-mono text-info">{selectedAlert.detector_type}</span>
                </div>
                <div className="kpi-mini">
                  <span className="field-label">Risk score</span>
                  <span className="font-mono text-critical font-bold">{selectedAlert.risk_score} / 100</span>
                </div>
              </div>

              <div className="drawer-card mb-3">
                <div className="card-sub-header">
                  <Activity size={14} className="text-info" />
                  <span>Detection Explanation</span>
                </div>
                <p className="incident-summary-text">{selectedAlert.explanation}</p>
              </div>

              <div className="drawer-card">
                <div className="card-sub-header">
                  <FileText size={14} className="text-tertiary" />
                  <span>Raw Normalized Alert Schema</span>
                </div>
                <pre className="evidence-pre">
                  {JSON.stringify(selectedAlert, null, 2)}
                </pre>
              </div>
            </div>

            <div className="modal-footer">
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setSelectedAlert(null)}
              >
                Close Inspector
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

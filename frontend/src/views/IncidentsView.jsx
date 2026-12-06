import React, { useMemo, useState } from 'react'
import {
  Search,
  X,
  Copy,
  Check,
  ArrowUpRight,
  ShieldAlert,
} from '../components/Icons'
import { Badge, StatusBadge } from '../components/Badge'
import { RiskScore } from '../components/RiskScore'
import { Pagination } from '../components/Pagination'
import { time, shortId, formatNumber } from '../utils/formatters'

export function IncidentsView({ incidents = [], onOpenIncident, initialSearch = '' }) {
  const [search, setSearch] = useState(initialSearch)
  const [severityFilter, setSeverityFilter] = useState('all') // 'all', 'critical', 'high', 'medium', 'low'
  const [statusFilter, setStatusFilter] = useState('all') // 'all', 'new', 'investigating', 'contained', 'closed'
  const [sortBy, setSortBy] = useState('risk_score') // 'risk_score', 'updated_at', 'alert_count'
  const [sortOrder, setSortOrder] = useState('desc') // 'asc', 'desc'
  const [currentPage, setCurrentPage] = useState(1)
  const [pageSize, setPageSize] = useState(25)
  const [copiedId, setCopiedId] = useState('')

  // Compute severity counts
  const severityCounts = useMemo(() => {
    const counts = { all: incidents.length, critical: 0, high: 0, medium: 0, low: 0 }
    for (const inc of incidents) {
      const sev = String(inc.severity || '').toLowerCase()
      if (counts[sev] !== undefined) counts[sev]++
    }
    return counts
  }, [incidents])

  // Compute status counts
  const statusCounts = useMemo(() => {
    const counts = { all: incidents.length, new: 0, investigating: 0, contained: 0, closed: 0 }
    for (const inc of incidents) {
      const st = String(inc.status || '').toLowerCase()
      if (counts[st] !== undefined) counts[st]++
    }
    return counts
  }, [incidents])

  // Filter & sort rows
  const filtered = useMemo(() => {
    return incidents.filter((row) => {
      // Severity filter
      if (severityFilter !== 'all' && String(row.severity || '').toLowerCase() !== severityFilter) {
        return false
      }
      // Status filter
      if (statusFilter !== 'all' && String(row.status || '').toLowerCase() !== statusFilter) {
        return false
      }
      // Search
      if (search.trim()) {
        const q = search.toLowerCase()
        const matchesTitle = row.title?.toLowerCase().includes(q)
        const matchesId = row.incident_id?.toLowerCase().includes(q)
        const matchesAsset = row.asset_name?.toLowerCase().includes(q)
        const matchesIp = row.primary_src_ip?.toLowerCase().includes(q)
        if (!matchesTitle && !matchesId && !matchesAsset && !matchesIp) return false
      }
      return true
    }).sort((a, b) => {
      let valA = a[sortBy]
      let valB = b[sortBy]
      if (sortBy === 'updated_at' || sortBy === 'created_at') {
        valA = new Date(valA || 0).getTime()
        valB = new Date(valB || 0).getTime()
      } else {
        valA = Number(valA) || 0
        valB = Number(valB) || 0
      }
      return sortOrder === 'desc' ? valB - valA : valA - valB
    })
  }, [incidents, severityFilter, statusFilter, search, sortBy, sortOrder])

  // Paginated slice
  const visiblePage = Math.min(currentPage, Math.max(1, Math.ceil(filtered.length / pageSize)))
  const paginatedRows = useMemo(() => {
    const start = (visiblePage - 1) * pageSize
    return filtered.slice(start, start + pageSize)
  }, [filtered, visiblePage, pageSize])

  const copyId = (e, id) => {
    e.stopPropagation()
    navigator.clipboard.writeText(id)
    setCopiedId(id)
    setTimeout(() => setCopiedId(''), 1800)
  }

  const hasActiveFilters = severityFilter !== 'all' || statusFilter !== 'all' || search.trim() !== ''

  const clearAllFilters = () => {
    setSeverityFilter('all')
    setStatusFilter('all')
    setSearch('')
    setCurrentPage(1)
  }

  return (
    <div className="workspace-view incident-queue">
      {/* View Header */}
      <div className="view-header">
        <div className="view-title-wrap">
          <h1 className="view-title">Incident queue</h1>
          <p className="view-subtitle">Review related alerts and prioritize investigations by risk.</p>
        </div>
      </div>

      <dl className="incident-summary-grid">
        <div className="header-stat-box">
          <dt className="stat-sub">Loaded incidents</dt>
          <dd className="stat-num">{formatNumber(incidents.length)}</dd>
        </div>
        <div className="header-stat-box">
          <dt className="stat-sub">Critical</dt>
          <dd className="stat-num text-critical">{formatNumber(severityCounts.critical)}</dd>
        </div>
        <div className="header-stat-box">
          <dt className="stat-sub">High severity</dt>
          <dd className="stat-num text-warning">{formatNumber(severityCounts.high)}</dd>
        </div>
      </dl>

      <section className="soc-panel table-panel" aria-label="Incident records">
        <div className="filter-toolbar">
          <div className="search-input-wrap">
            <Search size={16} className="text-muted" />
            <input
              type="text"
              className="search-input"
              placeholder="Search by title, IP, asset, or ID"
              aria-label="Search incidents"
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
                onClick={() => {
                  setSearch('')
                  setCurrentPage(1)
                }}
                aria-label="Clear search"
              >
                <X size={12} />
              </button>
            )}
          </div>

          <select
            className="filter-select"
            aria-label="Severity"
            value={severityFilter}
            onChange={(e) => {
              setSeverityFilter(e.target.value)
              setCurrentPage(1)
            }}
          >
            <option value="all">All severities</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>

          <select
            className="filter-select"
            aria-label="Status"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value)
              setCurrentPage(1)
            }}
          >
            <option value="all">All statuses</option>
            <option value="new">New ({statusCounts.new})</option>
            <option value="investigating">Investigating ({statusCounts.investigating})</option>
            <option value="contained">Contained ({statusCounts.contained})</option>
            <option value="closed">Closed ({statusCounts.closed})</option>
          </select>

          <select
            className="filter-select"
            aria-label="Sort incidents"
            value={`${sortBy}:${sortOrder}`}
            onChange={(e) => {
              const [sb, so] = e.target.value.split(':')
              setSortBy(sb)
              setSortOrder(so)
              setCurrentPage(1)
            }}
          >
            <option value="risk_score:desc">Highest risk</option>
            <option value="risk_score:asc">Lowest risk</option>
            <option value="alert_count:desc">Most alerts</option>
            <option value="updated_at:desc">Recently updated</option>
          </select>

          {hasActiveFilters && (
            <button
              type="button"
              className="btn btn-secondary btn-clear-filters"
              onClick={clearAllFilters}
            >
              <X size={12} />
              <span>Clear filters</span>
            </button>
          )}
        </div>

        <div className="table-header-bar">
          <div className="table-meta-summary">
            <strong>{formatNumber(filtered.length)}</strong> {filtered.length === 1 ? 'incident' : 'incidents'}
            {hasActiveFilters && <span className="filtered-indicator">of {formatNumber(incidents.length)}</span>}
          </div>
        </div>

        {filtered.length === 0 ? (
          <div className="table-empty-state">
            <span className="empty-state-icon"><ShieldAlert size={22} /></span>
            <h3>{hasActiveFilters ? 'No matching incidents' : 'No incidents recorded'}</h3>
            <p>{hasActiveFilters ? 'Change your search or filters to see more results.' : 'Incidents appear when the detection pipeline correlates alerts from imported network flows.'}</p>
            {hasActiveFilters && (
              <button type="button" className="btn btn-secondary mt-2" onClick={clearAllFilters}>
                Reset all filters
              </button>
            )}
          </div>
        ) : (
          <div className="table-responsive" role="region" aria-label="Incident table" tabIndex={0}>
            <table className="soc-table">
              <thead>
                <tr>
                  <th>Severity</th>
                  <th>Incident</th>
                  <th>Asset</th>
                  <th>Source IP</th>
                  <th>Risk</th>
                  <th>Alerts</th>
                  <th>Status</th>
                  <th>Last seen</th>
                  <th aria-label="Action"></th>
                </tr>
              </thead>
              <tbody>
                {paginatedRows.map((inc) => (
                  <tr
                    key={inc.incident_id}
                    className="clickable"
                    onClick={() => onOpenIncident(inc.incident_id)}
                  >
                    <td>
                      <Badge variant={inc.severity} size="sm">
                        {inc.severity}
                      </Badge>
                    </td>

                    <td className="incident-name-cell">
                      <div className="table-main-text" title={inc.summary || undefined}>{inc.title}</div>
                      <div className="id-cell table-sub-text font-mono">
                        <span>{shortId(inc.incident_id, 14)}</span>
                        <button
                          type="button"
                          className="btn-copy-mini"
                          onClick={(e) => copyId(e, inc.incident_id)}
                          title="Copy full incident ID"
                        >
                          {copiedId === inc.incident_id ? (
                            <Check size={11} className="text-healthy" />
                          ) : (
                            <Copy size={11} />
                          )}
                        </button>
                      </div>
                    </td>

                    <td>
                      <div className="asset-tag font-mono">{inc.asset_name || inc.asset_id || 'Unknown asset'}</div>
                    </td>

                    <td>
                      <span className="font-mono">
                        {inc.primary_src_ip || '—'}
                      </span>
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
                          onOpenIncident(inc.incident_id)
                        }}
                      >
                        Investigate <ArrowUpRight size={13} />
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
          page={visiblePage}
          pageSize={pageSize}
          onPageChange={setCurrentPage}
          onPageSizeChange={setPageSize}
        />
      </section>
    </div>
  )
}

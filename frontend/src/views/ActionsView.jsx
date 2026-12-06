import React, { useMemo, useState } from 'react'
import {
  FileText,
  Search,
  Filter,
  X,
  Lock,
  ShieldAlert,
  Activity,
  CheckCircle2,
  Clock,
  User,
  ArrowUpRight,
} from '../components/Icons'
import { Badge } from '../components/Badge'
import { Pagination } from '../components/Pagination'
import { formatResponseReason, time, shortId, formatNumber } from '../utils/formatters'

export function ActionsView({ actions = [], onSelectIncident }) {
  const [search, setSearch] = useState('')
  const [actionTypeFilter, setActionTypeFilter] = useState('all')
  const [currentPage, setCurrentPage] = useState(1)
  const [pageSize, setPageSize] = useState(25)

  // Compute action type options
  const actionTypes = useMemo(() => {
    const set = new Set()
    for (const a of actions) {
      if (a.action_type) set.add(a.action_type)
    }
    return Array.from(set)
  }, [actions])

  // Filter actions
  const filtered = useMemo(() => {
    return actions.filter((act) => {
      if (actionTypeFilter !== 'all' && act.action_type !== actionTypeFilter) {
        return false
      }
      if (search.trim()) {
        const q = search.toLowerCase()
        const matchesType = act.action_type?.toLowerCase().includes(q)
        const matchesInc = act.incident?.toLowerCase().includes(q)
        const matchesActor = act.actor?.toLowerCase().includes(q)
        const matchesReason = formatResponseReason(act.reason).toLowerCase().includes(q)
        const matchesId = act.action_id?.toLowerCase().includes(q)
        if (!matchesType && !matchesInc && !matchesActor && !matchesReason && !matchesId) {
          return false
        }
      }
      return true
    })
  }, [actions, actionTypeFilter, search])

  const paginatedRows = useMemo(() => {
    const start = (currentPage - 1) * pageSize
    return filtered.slice(start, start + pageSize)
  }, [filtered, currentPage, pageSize])

  const hasActiveFilters = actionTypeFilter !== 'all' || search.trim() !== ''

  const clearAllFilters = () => {
    setActionTypeFilter('all')
    setSearch('')
    setCurrentPage(1)
  }

  return (
    <div className="workspace-view">
      {/* View Header */}
      <div className="view-header">
        <div className="view-title-wrap">
          <h1 className="view-title">Response log</h1>
          <p className="view-subtitle">Review GoGrab controls and simulated responses.</p>
        </div>

        <div className="view-header-stats">
          <div className="header-stat-box">
            <span className="stat-num">{formatNumber(actions.length)}</span>
            <span className="stat-sub">Actions executed</span>
          </div>
          <div className="header-stat-box">
            <span className="stat-num text-healthy">{formatNumber(actions.filter((action) => action.mode === 'enforced').length)}</span>
            <span className="stat-sub">Device controls enforced</span>
          </div>
          <div className="header-stat-box">
            <span className="stat-num text-info">Immutable</span>
            <span className="stat-sub">Audit ledger</span>
          </div>
        </div>
      </div>

      {/* Control Toolbar */}
      <div className="filter-toolbar">
        <div className="search-input-wrap">
          <Search size={14} className="text-muted" />
          <input
            type="text"
            className="search-input"
            placeholder="Search by action, incident, analyst, or reason"
            aria-label="Search responses"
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

        {actionTypes.length > 0 && (
          <div className="filter-group">
            <span className="filter-group-label">Action type</span>
            <select
              className="filter-select"
              aria-label="Response type"
              value={actionTypeFilter}
              onChange={(e) => {
                setActionTypeFilter(e.target.value)
                setCurrentPage(1)
              }}
            >
              <option value="all">All Action Types ({actions.length})</option>
              {actionTypes.map((type) => (
                <option key={type} value={type}>
                  {type}
                </option>
              ))}
            </select>
          </div>
        )}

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
            <strong>{filtered.length.toLocaleString()}</strong> audited defense actions
          </div>
        </div>

        {filtered.length === 0 ? (
          <div className="table-empty-state">
            <FileText size={28} className="text-muted" />
            <h3>No mitigation actions recorded yet</h3>
            <p>
              This log shows enforced GoGrab controls and simulated incident responses.
            </p>
          </div>
        ) : (
          <div className="table-responsive">
            <table className="soc-table">
              <thead>
                <tr>
                  <th>Executed Timestamp</th>
                  <th>Action Type</th>
                  <th>Correlated Incident</th>
                  <th>Mode</th>
                  <th>Authorizing Actor</th>
                  <th>Analyst Justification</th>
                  <th>Result Summary</th>
                </tr>
              </thead>
              <tbody>
                {paginatedRows.map((act) => (
                  <tr key={act.action_id}>
                    <td className="font-mono text-tertiary">{time(act.requested_at)}</td>

                    <td>
                      <span className={`action-type-pill ${act.action_type === 'ISOLATE_DEVICE' ? 'is-danger' : 'is-info'}`}>
                        {act.action_type}
                      </span>
                    </td>

                    <td>
                      <div className="incident-link-cell">
                        <span className="table-main-text font-semibold">{act.incident || 'Incident'}</span>
                        {act.incident_id && (
                          <button
                            type="button"
                            className="btn-link-mini font-mono"
                            onClick={() => onSelectIncident?.(act.incident_id)}
                            title="Open incident in investigation drawer"
                          >
                            <span>{shortId(act.incident_id, 14)}</span>
                            <ArrowUpRight size={11} />
                          </button>
                        )}
                      </div>
                    </td>

                    <td>
                      <span className="mode-pill font-mono">{act.mode || 'simulated'}</span>
                    </td>

                    <td>
                      <div className="actor-cell">
                        <User size={12} className="text-muted" />
                        <span>{act.actor || 'Analyst'}</span>
                      </div>
                    </td>

                    <td>
                      <span className="reason-text text-secondary" title={formatResponseReason(act.reason)}>
                        "{formatResponseReason(act.reason)}"
                      </span>
                    </td>

                    <td>
                      <span className="result-text font-mono text-tertiary">{act.result}</span>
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
    </div>
  )
}

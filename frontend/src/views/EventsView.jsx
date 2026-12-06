import React, { useMemo, useState } from 'react'
import {
  Radio,
  Search,
  Filter,
  X,
  Download,
  Copy,
  Check,
  Server,
  Activity,
  Layers,
} from '../components/Icons'
import { Pagination } from '../components/Pagination'
import { time, formatBytes, formatNumber } from '../utils/formatters'

export function EventsView({ events = [], source, onChangeSource }) {
  const [search, setSearch] = useState('')
  const [protocolFilter, setProtocolFilter] = useState('all') // 'all', 'tcp', 'udp', 'icmp'
  const [connectionFilter, setConnectionFilter] = useState('all')
  const [currentPage, setCurrentPage] = useState(1)
  const [pageSize, setPageSize] = useState(25)
  const [exportFormat, setExportFormat] = useState('csv')
  const [copiedText, setCopiedText] = useState('')

  // Compute protocol counts
  const protocolCounts = useMemo(() => {
    const counts = { all: events.length, tcp: 0, udp: 0, icmp: 0, other: 0 }
    for (const ev of events) {
      const proto = String(ev.protocol || '').toLowerCase()
      if (counts[proto] !== undefined) counts[proto]++
      else counts.other++
    }
    return counts
  }, [events])

  // Filter events
  const filtered = useMemo(() => {
    return events.filter((ev) => {
      if (protocolFilter !== 'all') {
        const proto = String(ev.protocol || '').toLowerCase()
        if (protocolFilter === 'other') {
          if (['tcp', 'udp', 'icmp'].includes(proto)) return false
        } else if (proto !== protocolFilter) {
          return false
        }
      }
      if (connectionFilter !== 'all' && String(ev.connection_state || '').toUpperCase() !== connectionFilter) {
        return false
      }
      if (search.trim()) {
        const q = search.toLowerCase()
        const matchesSrc = ev.src_ip?.toLowerCase().includes(q)
        const matchesDst = ev.dst_ip?.toLowerCase().includes(q)
        const matchesDev = ev.device_id?.toLowerCase().includes(q)
        const matchesService = ev.service?.toLowerCase().includes(q)
        const matchesType = ev.event_type?.toLowerCase().includes(q)
        const matchesMessage = ev.message?.toLowerCase().includes(q)
        const matchesPort = String(ev.src_port) === q || String(ev.dst_port) === q
        if (!matchesSrc && !matchesDst && !matchesDev && !matchesService && !matchesType && !matchesMessage && !matchesPort) {
          return false
        }
      }
      return true
    })
  }, [events, protocolFilter, connectionFilter, search])

  const paginatedRows = useMemo(() => {
    const start = (currentPage - 1) * pageSize
    return filtered.slice(start, start + pageSize)
  }, [filtered, currentPage, pageSize])

  const copyToClipboard = (e, text) => {
    e.stopPropagation()
    navigator.clipboard.writeText(text)
    setCopiedText(text)
    setTimeout(() => setCopiedText(''), 1800)
  }

  const setQuickIpFilter = (ip) => {
    setSearch(ip)
    setCurrentPage(1)
  }

  const hasActiveFilters = protocolFilter !== 'all' || connectionFilter !== 'all' || search.trim() !== ''

  const clearAllFilters = () => {
    setProtocolFilter('all')
    setConnectionFilter('all')
    setSearch('')
    setCurrentPage(1)
  }

  return (
    <div className="workspace-view">
      {/* View Header */}
      <div className="view-header">
        <div className="view-title-wrap">
          <h1 className="view-title">Events</h1>
          <p className="view-subtitle">Search network flows and device logs.</p>
        </div>

        <div className="view-header-stats">
          <div className="header-stat-box">
            <span className="stat-num">{formatNumber(events.length)}</span>
            <span className="stat-sub">Loaded events</span>
          </div>
          <div className="header-stat-box">
            <span className="stat-num text-info">{formatNumber(protocolCounts.tcp)}</span>
            <span className="stat-sub">TCP sessions</span>
          </div>
          <div className="header-stat-box">
            <span className="stat-num text-healthy">{formatNumber(protocolCounts.udp)}</span>
            <span className="stat-sub">UDP flows</span>
          </div>
        </div>
      </div>

      {/* Control Bar */}
      <div className="filter-toolbar">
        {/* Search */}
        <div className="search-input-wrap">
          <Search size={14} className="text-muted" />
          <input
            type="text"
            className="search-input"
            placeholder="Search by IP, port, device, or event"
            aria-label="Search events"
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

        <div className="filter-group">
          <label className="filter-group-label" htmlFor="event-source">Source</label>
          <select
            id="event-source"
            className="filter-select"
            value={source}
            onChange={(e) => {
              clearAllFilters()
              onChangeSource(e.target.value)
            }}
          >
            <option value="all">All events</option>
            <option value="device_logs">Device logs</option>
            <option value="network_flows">Network flows</option>
          </select>
        </div>

        {/* Protocol Pills */}
        {source !== 'device_logs' && (
          <div className="filter-group">
            <span className="filter-group-label">Protocol</span>
            {['all', 'tcp', 'udp', 'icmp'].map((proto) => (
              <button
                key={proto}
                type="button"
                className={`filter-pill ${protocolFilter === proto ? 'active' : ''}`}
                onClick={() => {
                  setProtocolFilter(proto)
                  setCurrentPage(1)
                }}
              >
                <span>{proto.toUpperCase()}</span>
                {proto !== 'all' && (
                  <span className="pill-count font-mono">{protocolCounts[proto] || 0}</span>
                )}
              </button>
            ))}
          </div>
        )}

        <div className="filter-group">
          <select
            className="filter-select"
            aria-label="Export format"
            value={exportFormat}
            onChange={(event) => setExportFormat(event.target.value)}
          >
            <option value="csv">CSV</option>
            <option value="tsv">TSV</option>
            <option value="jsonl">JSON Lines</option>
          </select>
          <a className="btn btn-secondary" href={`/api/events/export?format=${exportFormat}`} download>
            <Download size={14} aria-hidden="true" />
            <span>Export all logs</span>
          </a>
        </div>

        {hasActiveFilters && (
          <button
            type="button"
            className="btn btn-secondary btn-clear-filters"
            onClick={clearAllFilters}
          >
            <X size={12} />
            <span>Clear</span>
          </button>
        )}
      </div>

      {/* Table Panel */}
      <div className="soc-panel table-panel">
        <div className="table-header-bar">
          <div className="table-meta-summary">
            <strong>{filtered.length.toLocaleString()}</strong> events
            {hasActiveFilters && <span className="filtered-indicator">of {formatNumber(events.length)} loaded</span>}
          </div>
        </div>

        {filtered.length === 0 ? (
          <div className="table-empty-state">
            <Radio size={28} className="text-muted" />
            <h3>No events match this view</h3>
            <p>Check the selected source and search filters.</p>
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
                  <th>Timestamp</th>
                  <th>Device / Asset</th>
                  <th>Source Flow</th>
                  <th style={{ width: '20px' }}></th>
                  <th>Destination Flow</th>
                  <th>Proto</th>
                  <th>Service / Device Event</th>
                  <th>Packets</th>
                  <th>Volume (Out / In)</th>
                  <th>State</th>
                </tr>
              </thead>
              <tbody>
                {paginatedRows.map((ev, idx) => (
                  <tr key={ev.event_id || idx}>
                    <td className="font-mono text-tertiary">{time(ev.timestamp)}</td>

                    <td>
                      <span className="font-mono text-secondary">{ev.device_id || 'Unknown device'}</span>
                    </td>

                    {ev.collection_mode === 'device_log' ? (
                      <td colSpan={8}>
                        <span className="service-tag font-mono">{ev.event_type}</span>
                        {ev.origin === 'simulator_auto' && <span> · Automatic simulator log</span>}
                        {ev.origin === 'simulator_scenario' && <span> · Simulator scenario</span>}
                        {ev.origin === 'device_control' && <span> · Device control</span>}
                        {ev.origin === 'operator_login' && <span className="font-mono"> · {ev.src_ip} → {ev.dst_ip}</span>}
                        {ev.message && <span> {ev.message}</span>}
                      </td>
                    ) : (
                      <>
                        <td>
                          <div className="flow-ip-wrap">
                            <button
                              type="button"
                              className="ip-link font-mono text-warning"
                              onClick={() => setQuickIpFilter(ev.src_ip)}
                              title={`Click to filter by ${ev.src_ip}`}
                            >
                              {ev.src_ip}
                            </button>
                            <span className="port-tag font-mono">:{ev.src_port}</span>
                          </div>
                        </td>

                        <td className="arrow-cell text-tertiary">→</td>

                        <td>
                          <div className="flow-ip-wrap">
                            <button
                              type="button"
                              className="ip-link font-mono"
                              onClick={() => setQuickIpFilter(ev.dst_ip)}
                              title={`Click to filter by ${ev.dst_ip}`}
                            >
                              {ev.dst_ip}
                            </button>
                            <span className="port-tag font-mono">:{ev.dst_port}</span>
                          </div>
                        </td>

                        <td>
                          <span className="proto-badge font-mono">
                            {String(ev.protocol || 'TCP').toUpperCase()}
                          </span>
                        </td>

                        <td>
                          <span className="service-tag font-mono">
                            {ev.service && ev.service !== '-' ? ev.service : '—'}
                          </span>
                        </td>

                        <td className="font-mono">{formatNumber(ev.packets ?? 0)}</td>

                        <td className="font-mono">
                          <span className="volume-up">{formatBytes(ev.bytes_out)}</span> /{' '}
                          <span className="volume-down">{formatBytes(ev.bytes_in)}</span>
                        </td>

                        <td>
                          <span className={`state-badge font-mono state-${String(ev.connection_state || 'con').toLowerCase()}`}>
                            {ev.connection_state || 'CON'}
                          </span>
                        </td>
                      </>
                    )}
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
          pageSizeOptions={[25, 50, 100, 250, 500, 1000]}
        />
      </div>
    </div>
  )
}

import React, { useMemo, useState } from 'react'
import {
  Shield,
  Search,
  Filter,
  X,
  AlertTriangle,
  Cpu,
  Layers,
  Database,
  ArrowUpRight,
  RefreshCw,
} from '../components/Icons'
import { Badge, StatusBadge } from '../components/Badge'
import { Pagination } from '../components/Pagination'
import { time, formatNumber } from '../utils/formatters'

export function BotnetView({ detections = [], onOpenIngest }) {
  const [search, setSearch] = useState('')
  const [familyFilter, setFamilyFilter] = useState('all')
  const [currentPage, setCurrentPage] = useState(1)
  const [pageSize, setPageSize] = useState(25)

  // Compute families
  const families = useMemo(() => {
    const set = new Set()
    for (const d of detections) {
      if (d.predicted_family) set.add(d.predicted_family)
    }
    return Array.from(set)
  }, [detections])

  // Filter detections
  const filtered = useMemo(() => {
    return detections.filter((d) => {
      if (familyFilter !== 'all' && d.predicted_family !== familyFilter) {
        return false
      }
      if (search.trim()) {
        const q = search.toLowerCase()
        const matchDev = d.device_name?.toLowerCase().includes(q)
        const matchFam = d.predicted_family?.toLowerCase().includes(q)
        const matchLabel = d.predicted_label?.toLowerCase().includes(q)
        const matchFile = d.source_file?.toLowerCase().includes(q)
        if (!matchDev && !matchFam && !matchLabel && !matchFile) return false
      }
      return true
    })
  }, [detections, familyFilter, search])

  const paginatedRows = useMemo(() => {
    const start = (currentPage - 1) * pageSize
    return filtered.slice(start, start + pageSize)
  }, [filtered, currentPage, pageSize])

  return (
    <div className="workspace-view">
      {/* View Header */}
      <div className="view-header">
        <div className="view-title-wrap">
          <h1 className="view-title">Botnet detections</h1>
          <p className="view-subtitle">Review botnet classifications from the N-BaIoT detection pipeline.</p>
        </div>

        <div className="view-header-stats">
          <div className="header-stat-box">
            <span className="stat-num">{formatNumber(detections.length)}</span>
            <span className="stat-sub">Botnet hits</span>
          </div>
          <div className="header-stat-box">
            <span className="stat-num text-warning">Mirai &amp; Bashlite</span>
            <span className="stat-sub">Supported families</span>
          </div>
          <div className="header-stat-box">
            <span className="stat-num text-healthy">N-BaIoT Engine</span>
            <span className="stat-sub">Signature model</span>
          </div>
        </div>
      </div>

      {/* Botnet Knowledge Matrix Cards */}
      <div className="botnet-family-grid">
        <div className="botnet-family-card">
          <div className="family-card-head">
            <span className="family-tag text-critical">Malware family</span>
            <h4>Mirai Botnet</h4>
          </div>
          <p className="family-desc">
            Autonomous spreading worm infecting IoT devices with weak telnet/SSH credentials, weaponized for massive DDoS attacks.
          </p>
          <div className="family-vectors">
            <span>Vectors: SYN Flood · ACK Flood · UDP Buffer Overflow · Fast IP Scanner</span>
          </div>
        </div>

        <div className="botnet-family-card">
          <div className="family-card-head">
            <span className="family-tag text-warning">Malware family</span>
            <h4>Bashlite (Gafgyt / Lizkebab)</h4>
          </div>
          <p className="family-desc">
            C-based Linux botnet exploiting busybox/uClibc vulnerabilities on IoT routers and digital video recorders.
          </p>
          <div className="family-vectors">
            <span>Vectors: Junk Packet Floods · TCP SYN Amplification · Port 23 Brute-force</span>
          </div>
        </div>

        <div className="botnet-family-card">
          <div className="family-card-head">
            <span className="family-tag text-info">Detection pipeline</span>
            <h4>N-BaIoT Statistical Features</h4>
          </div>
          <p className="family-desc">
            Extracts behavioral snapshots across 5 sliding time windows (100ms, 500ms, 1.5s, 10s, 1min) across packet size, rate, and jitter.
          </p>
          <div className="family-vectors">
            <span>115 Behavioral Features · Autoencoder Anomaly Scoring</span>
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
            placeholder="Search by device, classification, or capture"
            aria-label="Search botnet detections"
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

        {families.length > 0 && (
          <div className="filter-group">
            <span className="filter-group-label">Malware family</span>
            <select
              className="filter-select"
              aria-label="Botnet family"
              value={familyFilter}
              onChange={(e) => {
                setFamilyFilter(e.target.value)
                setCurrentPage(1)
              }}
            >
              <option value="all">All Families</option>
              {families.map((fam) => (
                <option key={fam} value={fam}>
                  {fam}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      {/* Table Panel */}
      <div className="soc-panel table-panel">
        <div className="table-header-bar">
          <div className="table-meta-summary">
            <strong>{filtered.length.toLocaleString()}</strong> stored N-BaIoT multi-class scan records
          </div>
        </div>

        {filtered.length === 0 ? (
          <div className="table-empty-state">
            <Shield size={32} className="text-info" />
            <h3>No stored N-BaIoT botnet scan records in current database</h3>
            <p>
              The current active telemetry dataset is loaded from the UNSW-NB15 flow suite. You can import N-BaIoT captures or trigger a botnet evaluation pipeline using the ingestion module.
            </p>
            <div className="empty-actions-row">
              <button
                type="button"
                className="btn btn-primary"
                onClick={onOpenIngest}
              >
                <Database size={13} />
                <span>Open Ingestion &amp; Demo Sandbox</span>
              </button>
            </div>
          </div>
        ) : (
          <div className="table-responsive">
            <table className="soc-table">
              <thead>
                <tr>
                  <th>Detected Timestamp</th>
                  <th>Source File / Capture</th>
                  <th>Device Identifier</th>
                  <th>Predicted Label</th>
                  <th>Malware Family</th>
                  <th>Botnet Probability</th>
                  <th>Model Confidence</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {paginatedRows.map((d, idx) => (
                  <tr key={d.detection_id || idx}>
                    <td className="font-mono text-tertiary">{time(d.detected_at)}</td>
                    <td className="font-mono text-secondary">{d.source_file || 'nbaiot-capture'}</td>
                    <td>
                      <span className="font-mono">{d.device_name || 'IoT Device'}</span>
                    </td>
                    <td>
                      <Badge variant="critical" size="sm">
                        {d.predicted_label || 'Attack'}
                      </Badge>
                    </td>
                    <td>
                      <span className="font-mono text-warning font-semibold">
                        {d.predicted_family || 'Mirai'}
                      </span>
                    </td>
                    <td className="font-mono">
                      {d.botnet_probability
                        ? `${(Number(d.botnet_probability) * 100).toFixed(1)}%`
                        : '—'}
                    </td>
                    <td className="font-mono">
                      {d.confidence
                        ? `${(Number(d.confidence) * 100).toFixed(1)}%`
                        : '—'}
                    </td>
                    <td>
                      <StatusBadge status={d.status || 'detected'} size="sm" />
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

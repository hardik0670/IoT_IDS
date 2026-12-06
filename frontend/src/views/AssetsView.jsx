import React, { useMemo, useState } from 'react'
import {
  Server,
  Search,
  Filter,
  X,
  Copy,
  Check,
  ShieldAlert,
  ArrowUpRight,
  Flame,
  Activity,
  Network,
} from '../components/Icons'
import { Badge } from '../components/Badge'
import { RiskScore } from '../components/RiskScore'
import { Pagination } from '../components/Pagination'
import { time, shortId, formatNumber } from '../utils/formatters'

export function AssetsView({ assets = [], onPivotToIncidents }) {
  const [search, setSearch] = useState('')
  const [criticalityFilter, setCriticalityFilter] = useState('all')
  const [currentPage, setCurrentPage] = useState(1)
  const [pageSize, setPageSize] = useState(25)
  const [copiedIp, setCopiedIp] = useState('')

  // Compute metrics
  const highRiskCount = useMemo(() => {
    return assets.filter((a) => (Number(a.max_risk) || 0) >= 60).length
  }, [assets])

  const totalAlertsAcrossAssets = useMemo(() => {
    return assets.reduce((sum, a) => sum + (Number(a.alert_count) || 0), 0)
  }, [assets])

  // Filter assets
  const filtered = useMemo(() => {
    return assets.filter((a) => {
      if (criticalityFilter !== 'all' && String(a.criticality || '').toLowerCase() !== criticalityFilter) {
        return false
      }
      if (search.trim()) {
        const q = search.toLowerCase()
        const matchesName = a.asset_name?.toLowerCase().includes(q)
        const matchesIp = a.ip_address?.toLowerCase().includes(q)
        const matchesType = a.asset_type?.toLowerCase().includes(q)
        const matchesSite = a.site?.toLowerCase().includes(q)
        const matchesZone = a.network_zone?.toLowerCase().includes(q)
        if (!matchesName && !matchesIp && !matchesType && !matchesSite && !matchesZone) return false
      }
      return true
    }).sort((a, b) => (Number(b.max_risk) || 0) - (Number(a.max_risk) || 0))
  }, [assets, criticalityFilter, search])

  const paginatedRows = useMemo(() => {
    const start = (currentPage - 1) * pageSize
    return filtered.slice(start, start + pageSize)
  }, [filtered, currentPage, pageSize])

  const copyIp = (e, ip) => {
    e.stopPropagation()
    navigator.clipboard.writeText(ip)
    setCopiedIp(ip)
    setTimeout(() => setCopiedIp(''), 1800)
  }

  const hasActiveFilters = criticalityFilter !== 'all' || search.trim() !== ''

  const clearAllFilters = () => {
    setCriticalityFilter('all')
    setSearch('')
    setCurrentPage(1)
  }

  return (
    <div className="workspace-view">
      {/* View Header */}
      <div className="view-header">
        <div className="view-title-wrap">
          <h1 className="view-title">Assets</h1>
          <p className="view-subtitle">Review monitored devices, network details, and risk exposure.</p>
        </div>

        <div className="view-header-stats">
          <div className="header-stat-box">
            <span className="stat-num">{formatNumber(assets.length)}</span>
            <span className="stat-sub">Monitored assets</span>
          </div>
          <div className="header-stat-box">
            <span className="stat-num text-critical">{formatNumber(highRiskCount)}</span>
            <span className="stat-sub">High risk exposure</span>
          </div>
          <div className="header-stat-box">
            <span className="stat-num text-warning">{formatNumber(totalAlertsAcrossAssets)}</span>
            <span className="stat-sub">Correlated alerts</span>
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
            placeholder="Search by name, IP, type, or zone"
            aria-label="Search assets"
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

        {/* Criticality Filter */}
        <div className="filter-group">
          <span className="filter-group-label">Criticality</span>
          {['all', 'critical', 'high', 'medium', 'low'].map((crit) => (
            <button
              key={crit}
              type="button"
              className={`filter-pill filter-pill-${crit} ${criticalityFilter === crit ? 'active' : ''}`}
              onClick={() => {
                setCriticalityFilter(crit)
                setCurrentPage(1)
              }}
            >
              <span>{crit.toUpperCase()}</span>
            </button>
          ))}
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
            <strong>{filtered.length.toLocaleString()}</strong> endpoints tracked in asset database
          </div>
        </div>

        {filtered.length === 0 ? (
          <div className="table-empty-state">
            <Server size={28} className="text-muted" />
            <h3>No assets match your search or filter</h3>
            <p>Try resetting the criticality filter or searching for another asset name or subnet.</p>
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
                  <th>Device / Asset Identifier</th>
                  <th>Device Classification</th>
                  <th>IP Address</th>
                  <th>Site & Network Zone</th>
                  <th>Criticality</th>
                  <th style={{ width: '130px' }}>Max Risk Exposure</th>
                  <th>Alert Exposure</th>
                  <th>Last Observed</th>
                  <th style={{ width: '120px' }}>Pivot</th>
                </tr>
              </thead>
              <tbody>
                {paginatedRows.map((asset, idx) => (
                  <tr key={asset.asset_id || asset.asset_name || asset.ip_address || idx}>
                    <td>
                      <div className="asset-primary-name font-mono">{asset.asset_name}</div>
                      <div className="table-sub-text font-mono text-tertiary">{shortId(asset.asset_id, 12)}</div>
                    </td>

                    <td>
                      <span className="text-secondary">{asset.asset_type || 'IoT Node'}</span>
                    </td>

                    <td>
                      <div className="id-cell">
                        <span className="font-mono text-warning font-semibold">
                          {asset.ip_address || '—'}
                        </span>
                        {asset.ip_address && (
                          <button
                            type="button"
                            className="btn-copy-mini"
                            onClick={(e) => copyIp(e, asset.ip_address)}
                            title="Copy IP"
                          >
                            {copiedIp === asset.ip_address ? (
                              <Check size={11} className="text-healthy" />
                            ) : (
                              <Copy size={11} />
                            )}
                          </button>
                        )}
                      </div>
                    </td>

                    <td>
                      <div>{asset.site || 'Unknown site'}</div>
                      <div className="table-sub-text font-mono text-info">{asset.network_zone || 'Unknown zone'}</div>
                    </td>

                    <td>
                      <Badge variant={asset.criticality || 'medium'} size="sm">
                        {asset.criticality || 'medium'}
                      </Badge>
                    </td>

                    <td>
                      <RiskScore value={asset.max_risk} />
                    </td>

                    <td className="font-mono">
                      <span className={asset.alert_count > 0 ? 'text-warning font-semibold' : 'text-tertiary'}>
                        {formatNumber(asset.alert_count)} alerts
                      </span>
                    </td>

                    <td className="font-mono text-tertiary">{time(asset.last_seen)}</td>

                    <td>
                      <button
                        type="button"
                        className="btn-table-action"
                        onClick={() => onPivotToIncidents?.(asset.asset_name)}
                        title={`Filter incidents targeting ${asset.asset_name}`}
                      >
                        <span>Filter Cases</span>
                        <ArrowUpRight size={11} />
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
    </div>
  )
}

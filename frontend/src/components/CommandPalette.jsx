import React, { useEffect, useState, useRef } from 'react'
import {
  Search,
  X,
  Shield,
  Activity,
  AlertTriangle,
  Server,
  Cpu,
  FileText,
  Radio,
  ArrowUpRight,
  Flame,
} from './Icons'

export function CommandPalette({
  isOpen,
  onClose,
  onNavigate,
  incidents = [],
  assets = [],
  onSelectIncident,
}) {
  const [query, setQuery] = useState('')
  const [selectedIndex, setSelectedIndex] = useState(0)
  const inputRef = useRef(null)

  useEffect(() => {
    if (isOpen) {
      setQuery('')
      setSelectedIndex(0)
      setTimeout(() => inputRef.current?.focus(), 50)
    }
  }, [isOpen])

  // Filter navigation & records
  const navItems = [
    { id: 'overview', title: 'SOC Overview', group: 'Navigation', icon: Activity },
    { id: 'incidents', title: 'Incident Queue', group: 'Navigation', icon: Flame },
    { id: 'alerts', title: 'Alert Queue', group: 'Navigation', icon: AlertTriangle },
    { id: 'events', title: 'Live Event Explorer', group: 'Navigation', icon: Radio },
    { id: 'assets', title: 'Asset Inventory', group: 'Navigation', icon: Server },
    { id: 'botnet-detections', title: 'Botnet Detection Forensics', group: 'Navigation', icon: Shield },
    { id: 'model-health', title: 'Detection & ML Health', group: 'Navigation', icon: Cpu },
    { id: 'actions', title: 'Response Audit Log', group: 'Navigation', icon: FileText },
  ]

  const filteredNav = navItems.filter((item) =>
    item.title.toLowerCase().includes(query.toLowerCase())
  )

  const filteredIncidents = (incidents || [])
    .filter(
      (inc) =>
        query.length >= 2 &&
        (inc.title?.toLowerCase().includes(query.toLowerCase()) ||
          inc.incident_id?.toLowerCase().includes(query.toLowerCase()) ||
          inc.asset_name?.toLowerCase().includes(query.toLowerCase()) ||
          inc.primary_src_ip?.includes(query))
    )
    .slice(0, 5)

  const filteredAssets = (assets || [])
    .filter(
      (a) =>
        query.length >= 2 &&
        (a.asset_name?.toLowerCase().includes(query.toLowerCase()) ||
          a.ip_address?.includes(query) ||
          a.site?.toLowerCase().includes(query.toLowerCase()))
    )
    .slice(0, 4)

  const allItems = [
    ...filteredNav.map((item) => ({ type: 'nav', ...item })),
    ...filteredIncidents.map((inc) => ({
      type: 'incident',
      id: inc.incident_id,
      title: inc.title,
      subtitle: `${inc.asset_name} · ${inc.primary_src_ip} · Risk ${inc.risk_score}`,
      item: inc,
    })),
    ...filteredAssets.map((asset) => ({
      type: 'asset',
      id: asset.asset_id,
      title: asset.asset_name,
      subtitle: `${asset.ip_address} · ${asset.site || 'Lab'} · Risk ${asset.max_risk}`,
      item: asset,
    })),
  ]

  useEffect(() => {
    setSelectedIndex(0)
  }, [query])

  const handleKeyDown = (e) => {
    if (e.key === 'Escape') {
      onClose()
    } else if (e.key === 'ArrowDown') {
      e.preventDefault()
      setSelectedIndex((prev) => (prev + 1) % Math.max(1, allItems.length))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setSelectedIndex((prev) => (prev - 1 + allItems.length) % Math.max(1, allItems.length))
    } else if (e.key === 'Enter') {
      e.preventDefault()
      const selected = allItems[selectedIndex]
      if (selected) {
        if (selected.type === 'nav') {
          onNavigate(selected.id)
          onClose()
        } else if (selected.type === 'incident') {
          onSelectIncident(selected.id)
          onClose()
        } else if (selected.type === 'asset') {
          onNavigate('assets')
          onClose()
        }
      }
    }
  }

  if (!isOpen) return null

  return (
    <div className="cmd-backdrop" onClick={onClose}>
      <div className="cmd-modal" role="dialog" aria-label="Search workspace" onClick={(e) => e.stopPropagation()} onKeyDown={handleKeyDown}>
        <div className="cmd-search-header">
          <Search size={18} className="cmd-search-icon" />
          <input
            ref={inputRef}
            type="text"
            className="cmd-input"
            placeholder="Search pages, assets, or incidents"
            aria-label="Search pages, assets, or incidents"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button type="button" className="cmd-esc-badge" onClick={onClose} aria-label="Close search">Esc</button>
        </div>

        <div className="cmd-results">
          {allItems.length === 0 ? (
            <div className="cmd-empty">
              <span>No matching results for "{query}"</span>
              <small>Try an IP address, asset name, or page title.</small>
            </div>
          ) : (
            <div className="cmd-list">
              {filteredNav.length > 0 && (
                <div className="cmd-group-label">Pages</div>
              )}
              {filteredNav.map((item, idx) => {
                const Icon = item.icon
                const isSelected = selectedIndex === idx
                return (
                  <button
                    key={item.id}
                    className={`cmd-item ${isSelected ? 'active' : ''}`}
                    onClick={() => {
                      onNavigate(item.id)
                      onClose()
                    }}
                    onMouseEnter={() => setSelectedIndex(idx)}
                  >
                    <div className="cmd-item-left">
                      <Icon size={16} className="cmd-item-icon" />
                      <span>{item.title}</span>
                    </div>
                  </button>
                )
              })}

              {filteredIncidents.length > 0 && (
                <div className="cmd-group-label">Incidents</div>
              )}
              {filteredIncidents.map((inc, idx) => {
                const realIdx = filteredNav.length + idx
                const isSelected = selectedIndex === realIdx
                return (
                  <button
                    key={inc.incident_id}
                    className={`cmd-item ${isSelected ? 'active' : ''}`}
                    onClick={() => {
                      onSelectIncident(inc.incident_id)
                      onClose()
                    }}
                    onMouseEnter={() => setSelectedIndex(realIdx)}
                  >
                    <div className="cmd-item-left">
                      <Flame size={16} className="cmd-item-icon text-critical" />
                      <div className="cmd-item-text">
                        <span>{inc.title}</span>
                        <small className="font-mono">{inc.primary_src_ip} · {inc.asset_name}</small>
                      </div>
                    </div>
                    <span className="cmd-item-meta font-mono">Risk {inc.risk_score}</span>
                  </button>
                )
              })}

              {filteredAssets.length > 0 && (
                <div className="cmd-group-label">Assets</div>
              )}
              {filteredAssets.map((asset, idx) => {
                const realIdx = filteredNav.length + filteredIncidents.length + idx
                const isSelected = selectedIndex === realIdx
                return (
                  <button
                    key={asset.asset_id}
                    className={`cmd-item ${isSelected ? 'active' : ''}`}
                    onClick={() => {
                      onNavigate('assets')
                      onClose()
                    }}
                    onMouseEnter={() => setSelectedIndex(realIdx)}
                  >
                    <div className="cmd-item-left">
                      <Server size={16} className="cmd-item-icon text-info" />
                      <div className="cmd-item-text">
                        <span>{asset.asset_name}</span>
                        <small className="font-mono">{asset.ip_address} · {asset.site}</small>
                      </div>
                    </div>
                    <ArrowUpRight size={14} className="cmd-item-meta" />
                  </button>
                )
              })}
            </div>
          )}
        </div>

        <div className="cmd-footer">
          <div className="cmd-footer-hints">
            <span><kbd>↑</kbd> <kbd>↓</kbd> Navigate</span>
            <span><kbd>↵</kbd> Select</span>
            <span><kbd>Esc</kbd> Close</span>
          </div>
        </div>
      </div>
    </div>
  )
}

import React from 'react'
import { Database, Pause, Play, Search } from './Icons'

const feedLabels = {
  connecting: 'Connecting to device feed',
  disabled: 'No live feed configured',
  connected: 'Device feed connected',
  disconnected: 'Device feed disconnected',
}

export function Header({ isLive, deviceFeed, onToggleLive, onOpenCommandPalette, onOpenIngestModal }) {
  return (
    <header className="soc-header">
      <div className="brand-title-wrap">
        <span className="brand-product">IoT AI IDS</span>
        <span className="brand-sub">Security operations</span>
      </div>

      <div className="header-center">
        <button
          type="button"
          className="header-search-trigger"
          onClick={onOpenCommandPalette}
          aria-label="Search workspace"
          aria-keyshortcuts="Control+K Meta+K"
        >
          <Search size={16} aria-hidden="true" />
          <span className="search-placeholder">Search workspace</span>
          <kbd className="kbd-shortcut">Ctrl K</kbd>
        </button>
      </div>

      <div className="header-right">
        {feedLabels[deviceFeed.state] && (
          <span
            className={`device-feed-status ${deviceFeed.state}`}
            role="status"
            title={deviceFeed.detail || feedLabels[deviceFeed.state]}
          >
            {feedLabels[deviceFeed.state]}
          </span>
        )}
        <button
          type="button"
          className={`live-status-pill ${isLive ? 'is-live' : 'is-paused'}`}
          onClick={onToggleLive}
          aria-label="Auto-refresh"
          aria-pressed={isLive}
          title={isLive ? 'Pause auto-refresh' : 'Resume auto-refresh'}
        >
          {isLive ? <Pause size={14} /> : <Play size={14} />}
          <span>{isLive ? 'Auto-refresh on' : 'Auto-refresh paused'}</span>
        </button>
        <button
          type="button"
          className="btn btn-primary header-import"
          onClick={onOpenIngestModal}
          aria-label="Import data"
          title="Import data"
        >
          <Database size={16} />
          <span>Import data</span>
        </button>
      </div>
    </header>
  )
}

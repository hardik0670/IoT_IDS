import React, { useCallback, useEffect, useRef, useState } from 'react'
import { Header } from './components/Header'
import { Sidebar } from './components/Sidebar'
import { CommandPalette } from './components/CommandPalette'
import { IncidentDrawer } from './components/IncidentDrawer'
import { IngestModal } from './components/IngestModal'

import { OverviewView } from './views/OverviewView'
import { IncidentsView } from './views/IncidentsView'
import { AlertsView } from './views/AlertsView'
import { EventsView } from './views/EventsView'
import { AssetsView } from './views/AssetsView'
import { BotnetView } from './views/BotnetView'
import { HealthView } from './views/HealthView'
import { ActionsView } from './views/ActionsView'

import { AlertTriangle, RefreshCw } from './components/Icons'

async function fetchApi(path, options, retries = 2) {
  try {
    const response = await fetch(`/api${path}`, options)
    const body = await response.json().catch(() => ({}))
    if (!response.ok) throw new Error(body.detail || `Request failed (${response.status})`)
    return body
  } catch (err) {
    if (retries > 0 && (!options?.method || options.method === 'GET')) {
      await new Promise((resolve) => setTimeout(resolve, 800))
      return fetchApi(path, options, retries - 1)
    }
    throw err
  }
}

export default function App() {
  const [page, setPage] = useState('incidents')
  const [pageResult, setPageResult] = useState(null)
  const [overview, setOverview] = useState({ metrics: {}, timeline: [], severity: [], incidents: [] })
  const [allAssets, setAllAssets] = useState([])
  const [selectedIncident, setSelectedIncident] = useState(null)

  const requestId = useRef(0)
  const activePage = useRef(null)
  const [isLive, setIsLive] = useState(true)
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false)
  const [isCommandPaletteOpen, setIsCommandPaletteOpen] = useState(false)
  const [isIngestModalOpen, setIsIngestModalOpen] = useState(false)
  const [assetPivotFilter, setAssetPivotFilter] = useState('')
  const [eventSource, setEventSource] = useState('all')
  const [deviceFeed, setDeviceFeed] = useState({ state: 'disabled' })
  const displayedFeedRevision = useRef(null)

  // Load active view data and overview summary
  const loadActivePageData = useCallback(async ({ background = false } = {}) => {
    if (activePage.current !== page) return
    const id = ++requestId.current
    if (!background) setPageResult((current) => current?.error ? null : current)

    try {
      const [pageData, overviewData, assetsData] = await Promise.all([
        fetchApi(page === 'events' ? `/events?source=${eventSource}` : `/${page}`),
        page === 'overview' ? Promise.resolve(null) : fetchApi('/overview'),
        fetchApi('/assets'),
      ])

      if (id !== requestId.current) return
      setPageResult({ page, data: pageData })
      if (page === 'overview') {
        setOverview(pageData)
      } else if (overviewData) {
        setOverview(overviewData)
      }
      if (assetsData && Array.isArray(assetsData)) {
        setAllAssets(assetsData)
      }
    } catch (err) {
      if (id !== requestId.current) return
      setPageResult((current) => {
        if (background && current?.page === page && !current.error) return current
        return { page, error: err.message }
      })
    }
  }, [page, eventSource])

  useEffect(() => {
    activePage.current = page
    loadActivePageData()
    return () => {
      activePage.current = null
      requestId.current += 1
    }
  }, [page, loadActivePageData])

  // Periodic polling when in LIVE mode
  useEffect(() => {
    if (!isLive) return
    const interval = setInterval(() => {
      loadActivePageData({ background: true })
    }, 15000)
    return () => clearInterval(interval)
  }, [isLive, loadActivePageData])

  useEffect(() => {
    let done = false
    let timer
    const refreshFeed = async () => {
      let delay = 1000
      try {
        const status = await fetchApi('/device-feed', undefined, 0)
        if (status.state === 'disabled') delay = 15000
        if (!done) {
          setDeviceFeed((previous) => (
            previous.state === status.state && previous.revision === status.revision
              && previous.detail === status.detail
              && JSON.stringify(previous.product_controls) === JSON.stringify(status.product_controls)
              ? previous : status
          ))
        }
      } catch {
        if (!done) {
          setDeviceFeed((previous) => previous.state === 'disabled' ? previous : {
            ...previous, state: 'disconnected', detail: 'IDS API unavailable.',
          })
        }
      } finally {
        if (!done) timer = setTimeout(refreshFeed, delay)
      }
    }
    refreshFeed()
    return () => {
      done = true
      clearTimeout(timer)
    }
  }, [])

  useEffect(() => {
    if (!isLive || !deviceFeed.revision || deviceFeed.revision === displayedFeedRevision.current) return
    displayedFeedRevision.current = deviceFeed.revision
    loadActivePageData({ background: true })
  }, [deviceFeed.revision, isLive, loadActivePageData])

  // Global Keyboard Shortcuts (Ctrl+K, Esc)
  useEffect(() => {
    const handleKeyDown = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setIsCommandPaletteOpen((prev) => !prev)
      } else if (e.key === 'Escape') {
        if (isCommandPaletteOpen) setIsCommandPaletteOpen(false)
        else if (isIngestModalOpen) setIsIngestModalOpen(false)
        else if (selectedIncident) setSelectedIncident(null)
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [isCommandPaletteOpen, isIngestModalOpen, selectedIncident])

  // Asset pivot helper
  const handlePivotToIncidents = (assetName) => {
    setAssetPivotFilter(assetName)
    setPage('incidents')
  }

  // Render view router
  const renderCurrentView = () => {
    if (pageResult?.page !== page) {
      return (
        <div className="view-loading-state" role="status">
          <RefreshCw size={22} className="spin text-info" />
          <span>Loading workspace data…</span>
        </div>
      )
    }

    const { data, error } = pageResult
    if (error) {
      return (
        <div className="view-error-state" role="alert">
          <AlertTriangle size={32} className="text-critical" />
          <h3>Failed to load workspace data</h3>
          <p>{error}</p>
          <button type="button" className="btn btn-secondary mt-2" onClick={loadActivePageData}>
            Retry
          </button>
        </div>
      )
    }

    switch (page) {
      case 'overview':
        return (
          <OverviewView
            data={data || overview}
            onOpenIncident={(id) => setSelectedIncident(id)}
            onNavigate={(dest) => setPage(dest)}
          />
        )
      case 'incidents':
        return (
          <IncidentsView
            key={assetPivotFilter}
            initialSearch={assetPivotFilter}
            incidents={Array.isArray(data) ? data : []}
            onOpenIncident={(id) => setSelectedIncident(id)}
          />
        )
      case 'alerts':
        return <AlertsView alerts={Array.isArray(data) ? data : []} />
      case 'events':
        return (
          <EventsView
            events={Array.isArray(data) ? data : []}
            source={eventSource}
            onChangeSource={setEventSource}
            isLive={isLive}
            onToggleLive={() => setIsLive(!isLive)}
            onRefresh={loadActivePageData}
          />
        )
      case 'assets':
        return (
          <AssetsView
            assets={Array.isArray(data) ? data : []}
            onPivotToIncidents={handlePivotToIncidents}
          />
        )
      case 'botnet-detections':
        return (
          <BotnetView
            detections={Array.isArray(data) ? data : []}
          />
        )
      case 'model-health':
        return (
          <HealthView
            data={data || {}}
            onOpenIngest={() => setIsIngestModalOpen(true)}
          />
        )
      case 'actions':
        return (
          <ActionsView
            actions={Array.isArray(data) ? data : []}
            onSelectIncident={(id) => setSelectedIncident(id)}
          />
        )
      default:
        return null
    }
  }

  const metrics = overview.metrics || {}

  return (
    <div className={`soc-app-root ${isSidebarCollapsed ? 'sidebar-is-collapsed' : ''}`}>
      {/* Top Header */}
      <Header
        isLive={isLive}
        deviceFeed={deviceFeed}
        onToggleLive={() => setIsLive(!isLive)}
        onOpenCommandPalette={() => setIsCommandPaletteOpen(true)}
        onOpenIngestModal={() => setIsIngestModalOpen(true)}
      />

      <div className="soc-body-layout">
        {/* Sidebar Navigation */}
        <Sidebar
          currentPage={page}
          onSelectPage={(newPage) => {
            setPage(newPage)
            setSelectedIncident(null)
          }}
          metrics={metrics}
          isCollapsed={isSidebarCollapsed}
          onToggleCollapse={() => setIsSidebarCollapsed(!isSidebarCollapsed)}
        />

        {/* Main Workspace Area */}
        <main className="soc-main-content">
          <div className="content-inner">{renderCurrentView()}</div>
        </main>
      </div>

      {/* Slide-in Investigation Drawer */}
      {selectedIncident && (
        <IncidentDrawer
          key={selectedIncident}
          id={selectedIncident}
          deviceFeed={deviceFeed}
          onClose={() => setSelectedIncident(null)}
          onRefresh={loadActivePageData}
        />
      )}

      {/* Global Command Palette (Ctrl+K) */}
      <CommandPalette
        isOpen={isCommandPaletteOpen}
        onClose={() => setIsCommandPaletteOpen(false)}
        onNavigate={(targetPage) => setPage(targetPage)}
        incidents={Array.isArray(overview.incidents) ? overview.incidents : []}
        assets={allAssets}
        onSelectIncident={(id) => setSelectedIncident(id)}
      />

      {/* Telemetry Ingestion Modal */}
      <IngestModal
        isOpen={isIngestModalOpen}
        onClose={() => setIsIngestModalOpen(false)}
        onRefreshData={loadActivePageData}
      />
    </div>
  )
}

import React from 'react'
import {
  Activity,
  ShieldAlert,
  AlertTriangle,
  Radio,
  Server,
  Shield,
  Cpu,
  FileText,
  ChevronLeft,
  ChevronRight,
  Lock,
} from './Icons'

export const NAVIGATION_ITEMS = [
  {
    group: 'Workspace',
    items: [
      { id: 'overview', label: 'Overview', icon: Activity, description: 'Threat posture & metrics' },
    ],
  },
  {
    group: 'Detection',
    items: [
      { id: 'incidents', label: 'Incidents', icon: ShieldAlert, badgeKey: 'open_incidents', description: 'Correlated priority cases' },
      { id: 'alerts', label: 'Alerts', icon: AlertTriangle, description: 'Detector findings & score' },
      { id: 'botnet-detections', label: 'Botnet detections', icon: Shield, description: 'N-BaIoT multi-class scans' },
    ],
  },
  {
    group: 'Network',
    items: [
      { id: 'events', label: 'Events', icon: Radio, description: 'Normalized flow stream' },
      { id: 'assets', label: 'Assets', icon: Server, description: 'Device posture & zones' },
    ],
  },
  {
    group: 'Operations',
    items: [
      { id: 'model-health', label: 'Detection health', icon: Cpu, description: 'ML metrics & coverage' },
      { id: 'actions', label: 'Response log', icon: FileText, description: 'Mitigation history' },
    ],
  },
]

export function Sidebar({ currentPage, onSelectPage, metrics, isCollapsed, onToggleCollapse }) {
  const collapseLabel = isCollapsed ? 'Expand sidebar' : 'Collapse sidebar'

  return (
    <aside className={`soc-sidebar ${isCollapsed ? 'is-collapsed' : ''}`}>
      <nav className="sidebar-nav-container" aria-label="Workspace">
        {NAVIGATION_ITEMS.map((section) => (
          <div key={section.group} className="nav-section">
            <div className="nav-group-title">{section.group}</div>
            <div className="nav-group-items">
              {section.items.map((item) => {
                const Icon = item.icon
                const isActive = currentPage === item.id
                const badgeCount = item.badgeKey ? metrics[item.badgeKey] : 0

                return (
                  <button
                    key={item.id}
                    type="button"
                    className={`nav-item-btn ${isActive ? 'active' : ''}`}
                    onClick={() => onSelectPage(item.id)}
                    aria-label={badgeCount > 0 ? `${item.label}, ${badgeCount} open` : item.label}
                    aria-current={isActive ? 'page' : undefined}
                    title={item.label}
                  >
                    <span className="nav-item-icon-wrap"><Icon size={17} /></span>
                    <span className="nav-item-title">{item.label}</span>
                    {badgeCount > 0 && <span className="nav-item-badge">{badgeCount}</span>}
                  </button>
                )
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="sidebar-footer">
        <div className="workspace-note" title="Local workspace. Network responses are simulated.">
          <Lock size={15} />
          <div>
            <strong>Local workspace</strong>
            <span>Network responses are simulated</span>
          </div>
        </div>
        <button
          type="button"
          className="collapse-toggle-btn"
          onClick={onToggleCollapse}
          title={collapseLabel}
          aria-label={collapseLabel}
          aria-expanded={!isCollapsed}
        >
          {isCollapsed ? <ChevronRight size={15} /> : <ChevronLeft size={15} />}
        </button>
      </div>
    </aside>
  )
}

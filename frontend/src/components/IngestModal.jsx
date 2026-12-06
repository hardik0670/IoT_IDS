import React, { useState } from 'react'
import { Upload, X, CheckCircle2, AlertTriangle, Database, FileText } from './Icons'

export function IngestModal({ isOpen, onClose, onRefreshData, onOpenIncident }) {
  const [busy, setBusy] = useState(false)
  const [importResult, setImportResult] = useState(null)
  const [errorMsg, setErrorMsg] = useState('')
  const [retrain, setRetrain] = useState(false)
  const [selectedFile, setSelectedFile] = useState(null)
  const isDeviceLog = /\.(jsonl|ndjson)$/i.test(selectedFile?.name || '')
  const summary = importResult?.summary

  if (!isOpen) return null

  const handleFileUpload = async (e) => {
    e.preventDefault()
    if (!selectedFile) return
    setBusy(true)
    setErrorMsg('')
    setImportResult(null)

    const formData = new FormData()
    formData.append('file', selectedFile)

    try {
      const res = await fetch(`/api/import?retrain=${retrain && !isDeviceLog}`, {
        method: 'POST',
        body: formData,
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'File import failed')
      setImportResult({ ...data, filename: selectedFile.name })
      setSelectedFile(null)
      await onRefreshData?.()
    } catch (err) {
      setErrorMsg(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" role="dialog" aria-labelledby="import-title" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div className="modal-title-wrap">
            <Database size={18} className="text-info" />
            <div>
              <h3 id="import-title">Import data</h3>
              <p>Upload captured network flows or device logs.</p>
            </div>
          </div>
          <button className="modal-close-btn" onClick={onClose} aria-label="Close modal">
            <X size={16} />
          </button>
        </div>

        <div className="modal-body">
          {errorMsg && (
            <div className="alert-box alert-box-critical">
              <AlertTriangle size={16} />
              <span>{errorMsg}</span>
            </div>
          )}

          {busy && <p role="status" className="ingest-desc">Analyzing events and preparing the batch summary…</p>}

          {importResult && (
            <div className="import-analysis">
              <div className="alert-box alert-box-success" role="status">
                <CheckCircle2 size={16} />
                <div>
                  <strong>Import analysis</strong>
                  <p>{importResult.filename} · {importResult.normalized_events.toLocaleString()} events analyzed · {importResult.total_alerts} alerts{summary && ` across ${summary.events_with_alerts} events`} · {importResult.incidents} related incidents</p>
                </div>
              </div>
              {summary && (
                <section className="ingest-option-card import-summary" aria-labelledby="batch-summary-title">
                  <div className="import-summary-heading">
                    <h4 id="batch-summary-title">{summary.source === 'gemini' ? 'Gemini batch summary' : 'Local batch summary'}</h4>
                    {summary.source === 'gemini' && summary.cached && <span className="soc-badge soc-badge-neutral">Cached</span>}
                  </div>
                  {summary.detail && <p className="ingest-desc">{summary.detail}</p>}
                  <div><h5>Activity overview</h5><p>{summary.overview}</p></div>
                  <div><h5>Security findings</h5><p>{summary.findings}</p></div>
                  <div><h5>Recommended next steps</h5><p>{summary.next_steps}</p></div>
                </section>
              )}
              {importResult.related_incidents.length ? (
                <details className="import-related">
                  <summary>Review related incidents ({importResult.incidents})</summary>
                  <ul className="import-findings">
                    {importResult.related_incidents.map((incident) => (
                      <li key={incident.incident_id} className="ingest-option-card">
                        <strong>{incident.title} · {incident.severity}</strong>
                        <p>{incident.explanation}</p>
                        <p>{incident.suggestion}</p>
                        <button type="button" className="btn btn-secondary" onClick={() => onOpenIncident(incident.incident_id)}>
                          Open incident for AI briefing
                        </button>
                      </li>
                    ))}
                  </ul>
                </details>
              ) : importResult.total_alerts === 0 && <p>No alerts matched the imported records. Review the telemetry in Events.</p>}
            </div>
          )}

          <div className="ingest-option-card">
            <div className="ingest-option-header">
              <Upload size={16} className="text-info" />
              <h4>Upload a telemetry file</h4>
            </div>
            <p className="ingest-desc">
              Import a dashboard export, CSV or TSV network flows, or JSON Lines device logs.
              Gemini receives a summary of activity and findings for the batch report.
            </p>

            <form onSubmit={handleFileUpload} className="upload-form">
              <label className="file-drop-area">
                <FileText size={20} className="text-muted" />
                <span className="file-prompt">
                  {selectedFile ? selectedFile.name : 'Choose a file'}
                </span>
                <span className="file-hint">CSV, TSV, JSONL, or NDJSON</span>
                <input
                  className="visually-hidden"
                  type="file"
                  accept=".csv,.tsv,.jsonl,.ndjson"
                  disabled={busy}
                  onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                />
              </label>

              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={retrain && !isDeviceLog}
                  onChange={(e) => setRetrain(e.target.checked)}
                  disabled={busy || isDeviceLog}
                />
                <span>Replace the flow model by retraining on labeled CSV or TSV flows</span>
              </label>

              <button
                type="submit"
                className="btn btn-primary w-full"
                disabled={busy || !selectedFile}
              >
                {busy ? 'Analyzing…' : 'Import file'}
              </button>
            </form>
          </div>
        </div>

        <div className="modal-footer">
          <span className="sim-mode-tag">
            Network responses are simulated.
          </span>
          <button className="btn btn-secondary" onClick={onClose}>
            Close
          </button>
        </div>
      </div>
    </div>
  )
}

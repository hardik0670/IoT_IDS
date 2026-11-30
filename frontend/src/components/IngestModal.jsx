import React, { useState } from 'react'
import { Upload, RefreshCw, X, CheckCircle2, AlertTriangle, Database, FileText } from './Icons'

export function IngestModal({ isOpen, onClose, onRefreshData }) {
  const [pendingAction, setPendingAction] = useState(null)
  const [successMsg, setSuccessMsg] = useState('')
  const [errorMsg, setErrorMsg] = useState('')
  const [retrain, setRetrain] = useState(true)
  const [selectedFile, setSelectedFile] = useState(null)
  const busy = pendingAction !== null
  const isDeviceLog = /\.(jsonl|ndjson)$/i.test(selectedFile?.name || '')

  if (!isOpen) return null

  const handleBuildDemo = async (demo) => {
    setPendingAction(demo)
    setErrorMsg('')
    setSuccessMsg('')
    try {
      const vending = demo === 'vending'
      const res = await fetch(vending ? '/api/demo/vending' : '/api/demo', { method: 'POST' })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'Demo environment build failed')
      setSuccessMsg(
        `${vending ? 'Vending-machine demo' : 'Network-flow demo'} loaded. ${data.normalized_events} events, ${data.total_alerts} alerts, and ${data.incidents} incidents.`
      )
      await onRefreshData?.()
    } catch (err) {
      setErrorMsg(err.message)
    } finally {
      setPendingAction(null)
    }
  }

  const handleFileUpload = async (e) => {
    e.preventDefault()
    if (!selectedFile) return
    setPendingAction('upload')
    setErrorMsg('')
    setSuccessMsg('')

    const formData = new FormData()
    formData.append('file', selectedFile)

    try {
      const res = await fetch(`/api/import?retrain=${retrain && !isDeviceLog}`, {
        method: 'POST',
        body: formData,
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || 'File import failed')
      setSuccessMsg(
        `Imported "${selectedFile.name}". ${data.normalized_events} events, ${data.total_alerts} alerts, and ${data.incidents} incidents.`
      )
      setSelectedFile(null)
      await onRefreshData?.()
    } catch (err) {
      setErrorMsg(err.message)
    } finally {
      setPendingAction(null)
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
              <p>Upload network flows or device logs, or load sample data.</p>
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

          {successMsg && (
            <div className="alert-box alert-box-success">
              <CheckCircle2 size={16} />
              <span>{successMsg}</span>
            </div>
          )}

          <p>Network-flow imports replace network alerts and incidents. Retraining replaces the saved flow model.</p>
          <div className="ingest-grid">
            {/* Demo Generator */}
            <div className="ingest-option-card">
              <div className="ingest-option-header">
                <RefreshCw size={16} className="text-warning" />
                <h4>Demo environment</h4>
              </div>
              <p className="ingest-desc">
                Load sample flows, train the flow models, and generate incidents for demonstration.
              </p>
              <button
                type="button"
                className="btn btn-secondary w-full"
                disabled={busy}
                onClick={() => handleBuildDemo('network')}
              >
                {pendingAction === 'network' ? (
                  <>
                    <RefreshCw size={14} className="spin" />
                    <span>Building demo…</span>
                  </>
                ) : (
                  'Build demo environment'
                )}
              </button>
              <button
                type="button"
                className="btn btn-secondary w-full mt-2"
                disabled={busy}
                onClick={() => handleBuildDemo('vending')}
              >
                {pendingAction === 'vending' ? 'Loading vending-machine demo…' : 'Load vending-machine demo'}
              </button>
            </div>

            {/* CSV Ingestion */}
            <div className="ingest-option-card">
              <div className="ingest-option-header">
                <Upload size={16} className="text-info" />
                <h4>Upload a telemetry file</h4>
              </div>
              <p className="ingest-desc">
                Import CSV or TSV network flows or JSON Lines device logs.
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
                  <span>Retrain models on imported flows</span>
                </label>

                <button
                  type="submit"
                  className="btn btn-primary w-full"
                  disabled={busy || !selectedFile}
                >
                  {pendingAction === 'upload' ? 'Importing…' : 'Import file'}
                </button>
              </form>
            </div>
          </div>
        </div>

        <div className="modal-footer">
          <span className="sim-mode-tag">
            Responses are simulated.
          </span>
          <button className="btn btn-secondary" onClick={onClose}>
            Close
          </button>
        </div>
      </div>
    </div>
  )
}

import React from 'react'
import {
  Cpu,
  CheckCircle2,
  AlertTriangle,
  Layers,
  Activity,
  FileText,
  Clock,
  Shield,
} from '../components/Icons'
import { Badge } from '../components/Badge'
import { time, formatNumber } from '../utils/formatters'

export function HealthView({ data = {}, onOpenIngest }) {
  const metrics = data.metrics || {}
  const runs = data.runs || []
  const detectors = data.detectors || []

  const matrix = metrics.confusion_matrix || [
    [null, null],
    [null, null],
  ]

  const attackType = metrics.attack_type || {}
  const classes = attackType.classes || []

  const maxDetectorAlerts = Math.max(...detectors.map((d) => d.alerts || 0), 1)

  return (
    <div className="workspace-view">
      {/* View Header */}
      <div className="view-header">
        <div className="view-title-wrap">
          <h1 className="view-title">Detection health</h1>
          <p className="view-subtitle">
            {data.metrics
              ? 'Saved network-flow evaluation and detector coverage for this workspace.'
              : 'Model metrics appear after a network-flow evaluation is saved.'}
          </p>
        </div>

        <div className="view-header-stats">
          <div className="header-stat-box">
            <span className="stat-num text-healthy">
              {Number.isFinite(metrics.f1) ? `${(metrics.f1 * 100).toFixed(1)}%` : 'Unavailable'}
            </span>
            <span className="stat-sub">MODEL F1 SCORE</span>
          </div>
          <div className="header-stat-box">
            <span className="stat-num text-info">
              {metrics.feature_count ?? 0}
            </span>
            <span className="stat-sub">Feature dimensions</span>
          </div>
          <div className="header-stat-box">
            <span className="stat-num">
              {runs.length}
            </span>
            <span className="stat-sub">Workspace training runs</span>
          </div>
        </div>
      </div>

      {/* Primary ML Metric Cards */}
      <section className="kpi-grid mb-3">
        <article className="kpi-card">
          <div className="kpi-header">
            <span className="kpi-title">Accuracy</span>
            <CheckCircle2 size={14} className="text-healthy" />
          </div>
          <div className="kpi-body">
            <strong className="kpi-number font-mono text-healthy">
              {Number.isFinite(metrics.accuracy) ? `${(metrics.accuracy * 100).toFixed(2)}%` : 'Unavailable'}
            </strong>
            <span className="kpi-caption">Correct test predictions</span>
          </div>
        </article>

        <article className="kpi-card">
          <div className="kpi-header">
            <span className="kpi-title">Attack precision</span>
            <Cpu size={14} className="text-info" />
          </div>
          <div className="kpi-body">
            <strong className="kpi-number font-mono text-info">
              {Number.isFinite(metrics.precision) ? `${(metrics.precision * 100).toFixed(2)}%` : 'Unavailable'}
            </strong>
            <span className="kpi-caption">Attack predictions that were correct</span>
          </div>
        </article>

        <article className="kpi-card">
          <div className="kpi-header">
            <span className="kpi-title">Attack recall</span>
            <Activity size={14} className="text-healthy" />
          </div>
          <div className="kpi-body">
            <strong className="kpi-number font-mono text-healthy">
              {Number.isFinite(metrics.recall) ? `${(metrics.recall * 100).toFixed(2)}%` : 'Unavailable'}
            </strong>
            <span className="kpi-caption">Attacks correctly detected</span>
          </div>
        </article>

        <article className="kpi-card">
          <div className="kpi-header">
            <span className="kpi-title">False positive rate</span>
            <AlertTriangle size={14} className="text-warning" />
          </div>
          <div className="kpi-body">
            <strong className="kpi-number font-mono text-warning">
              {Number.isFinite(metrics.false_positive_rate) ? `${(metrics.false_positive_rate * 100).toFixed(2)}%` : 'Unavailable'}
            </strong>
            <span className="kpi-caption">Benign flows wrongly alerted</span>
          </div>
        </article>

        <article className="kpi-card">
          <div className="kpi-header">
            <span className="kpi-title">Training samples</span>
            <Layers size={14} className="text-tertiary" />
          </div>
          <div className="kpi-body">
            <strong className="kpi-number font-mono">
              {formatNumber(metrics.training_rows ?? 0)}
            </strong>
            <span className="kpi-caption">Flows used to train the model</span>
          </div>
        </article>

        <article className="kpi-card">
          <div className="kpi-header">
            <span className="kpi-title">Test samples</span>
            <Layers size={14} className="text-tertiary" />
          </div>
          <div className="kpi-body">
            <strong className="kpi-number font-mono">
              {formatNumber(metrics.test_rows ?? 0)}
            </strong>
            <span className="kpi-caption">Out-of-sample test flows</span>
          </div>
        </article>
      </section>

      {/* Confusion Matrix and Attack Taxonomies Split */}
      <section className="overview-split-section mb-3">
        {/* Confusion Matrix Panel */}
        <article className="soc-panel">
          <div className="panel-header">
            <div className="panel-title-group">
              <Cpu size={15} className="text-info" />
              <h3>Confusion matrix</h3>
            </div>
            <span className="panel-note font-mono">Test Set: {metrics.test_rows == null ? 'Unavailable' : formatNumber(metrics.test_rows)} flows</span>
          </div>
          <div className="panel-body">
            <div className="confusion-matrix-container">
              <div className="cm-header-row">
                <div className="cm-corner-label">PREDICTED →<br />ACTUAL ↓</div>
                <div className="cm-col-label">Predicted benign</div>
                <div className="cm-col-label">Predicted attack</div>
              </div>

              {/* Row 1: Actual Benign */}
              <div className="cm-row">
                <div className="cm-row-label">Actual benign</div>
                <div className="cm-cell cm-cell-tn">
                  <div className="cm-cell-val font-mono">{matrix[0]?.[0] == null ? 'Unavailable' : formatNumber(matrix[0][0])}</div>
                  <div className="cm-cell-tag">True negative</div>
                </div>
                <div className="cm-cell cm-cell-fp">
                  <div className="cm-cell-val font-mono text-warning">{matrix[0]?.[1] == null ? 'Unavailable' : formatNumber(matrix[0][1])}</div>
                  <div className="cm-cell-tag text-warning">False positive</div>
                </div>
              </div>

              {/* Row 2: Actual Attack */}
              <div className="cm-row">
                <div className="cm-row-label">Actual attack</div>
                <div className="cm-cell cm-cell-fn">
                  <div className="cm-cell-val font-mono text-critical">{matrix[1]?.[0] == null ? 'Unavailable' : formatNumber(matrix[1][0])}</div>
                  <div className="cm-cell-tag text-critical">False negative</div>
                </div>
                <div className="cm-cell cm-cell-tp">
                  <div className="cm-cell-val font-mono text-healthy">{matrix[1]?.[1] == null ? 'Unavailable' : formatNumber(matrix[1][1])}</div>
                  <div className="cm-cell-tag text-healthy">True positive</div>
                </div>
              </div>
            </div>

            <div className="cm-notes-footer">
              <span>Classifier validation only. Random row splits may share device patterns across training and testing; use held-out devices or time periods for final accuracy claims.</span>
            </div>
          </div>
        </article>

        {/* Attack Category Taxonomy Panel */}
        <article className="soc-panel">
          <div className="panel-header">
            <div className="panel-title-group">
              <Shield size={15} className="text-warning" />
              <h3>Multi-Class Attack Taxonomy Coverage</h3>
            </div>
            <span className="panel-note font-mono">{classes.length} Classes</span>
          </div>
          <div className="panel-body">
            <p className="taxonomy-desc">
              Attack categories available in the saved model evaluation:
            </p>

            <div className="taxonomy-chips-grid">
              {classes.map((cls) => (
                <div key={cls} className="taxonomy-chip">
                  <span className="taxonomy-dot" />
                  <span className="taxonomy-name font-mono">{cls.toUpperCase()}</span>
                </div>
              ))}
            </div>

            <div className="model-architecture-card">
              <div className="card-sub-header">
                <Cpu size={14} className="text-info" />
                <span>Feature Pipeline &amp; Model Lineage</span>
              </div>
              <div className="arch-specs font-mono">
                <div>Model: Random Forest + Isolation Forest</div>
                <div>Dimensionality: {metrics.feature_count ?? 'Unavailable'} encoded features</div>
                <div>Storage: Serialized pipeline in model artifact store</div>
              </div>
            </div>
          </div>
        </article>
      </section>

      <section className="soc-panel mb-3">
        <div className="panel-header"><h3>Threshold comparison</h3></div>
        <div className="panel-body">
          <p>Higher classifier thresholds can reduce false alarms while missing more attacks. This table does not change detection settings. Evaluate a chosen threshold on a separate untouched test set.</p>
          <p>Summary metrics use threshold 0.5 and exclude rule and anomaly alerts. Synthetic data metrics do not establish real-world accuracy.</p>
          {(metrics.threshold_comparison || []).length ? <div className="table-responsive"><table className="soc-table">
            <thead><tr><th>Threshold</th><th>Precision</th><th>Recall</th><th>False alarms</th><th>Missed attacks</th></tr></thead>
            <tbody>{metrics.threshold_comparison.map(row => <tr key={row.threshold}><td>{row.threshold}</td><td>{(row.precision * 100).toFixed(2)}%</td><td>{(row.recall * 100).toFixed(2)}%</td><td>{row.false_positives}</td><td>{row.missed_attacks}</td></tr>)}</tbody>
          </table></div> : <p>Retrain a model to populate threshold comparisons.</p>}
        </div>
      </section>

      {/* Detector Trigger Volume Breakdown */}
      <section className="soc-panel mb-3">
        <div className="panel-header">
          <div className="panel-title-group">
            <Activity size={15} className="text-info" />
            <h3>Active Detector Engine Alert Coverage</h3>
          </div>
          <span className="panel-note font-mono">{detectors.length} Detectors Active</span>
        </div>
        <div className="panel-body">
          <div className="detector-bars-container">
            {detectors.map((det) => {
              const count = det.alerts || 0
              const barPercent = (count / maxDetectorAlerts) * 100
              return (
                <div key={det.detector_name} className="detector-bar-row">
                  <div className="detector-info">
                    <span className="detector-name">{det.detector_name}</span>
                    <span className="detector-type font-mono">{det.detector_type}</span>
                  </div>
                  <div className="detector-track-wrap">
                    <div className="detector-track">
                      <div
                        className={`detector-bar-fill fill-${det.detector_type}`}
                        style={{ width: `${barPercent}%` }}
                      />
                    </div>
                  </div>
                  <div className="detector-count font-mono font-bold">
                    {formatNumber(count)} alerts
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      </section>

      {/* Model Training Run History */}
      <section className="soc-panel">
        <div className="panel-header">
          <div className="panel-title-group">
            <Clock size={15} className="text-tertiary" />
            <h3>Model Training Run Ledger</h3>
          </div>
          <span className="panel-note font-mono">{runs.length} Runs Logged</span>
        </div>
        <div className="table-responsive">
          <table className="soc-table">
            <thead>
              <tr>
                <th>Trained Timestamp</th>
                <th>Run Identifier</th>
                <th>Model Version</th>
                <th>Training Samples</th>
                <th>Engineered Features</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((run) => (
                <tr key={run.run_id}>
                  <td className="font-mono text-tertiary">{time(run.trained_at)}</td>
                  <td className="font-mono text-secondary">{run.run_id}</td>
                  <td>
                    <Badge variant="healthy" size="sm">
                      v{run.model_version || '0.1.0'}
                    </Badge>
                  </td>
                  <td className="font-mono">{formatNumber(run.training_rows)} rows</td>
                  <td className="font-mono">{run.feature_count} features</td>
                  <td>
                    <span className="status-pill status-pill-success status-pill-sm">
                      <span className="status-pill-dot" />
                      <span>Completed</span>
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}

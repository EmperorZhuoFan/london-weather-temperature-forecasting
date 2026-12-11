import { useEffect, useMemo, useState } from 'react'
import { MetricTrend } from '../components/monitoring/Charts'
import { formatMetric, formatTimestamp, getMonitoringRuns, type MonitoringRun } from '../lib/monitoring'
import './Monitoring.css'

const metrics = [
  { key: 'mae', label: 'Mean absolute error', suffix: '°C' },
  { key: 'rmse', label: 'Root mean squared error', suffix: '°C' },
  { key: 'r2', label: 'R² score', suffix: '' },
  { key: 'drifted_column_share', label: 'Drifted feature share', suffix: '%' },
] as const

export function Monitoring() {
  const [runs, setRuns] = useState<MonitoringRun[]>([])
  const [selectedId, setSelectedId] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    getMonitoringRuns()
      .then((result) => {
        if (!active) return
        setRuns(result)
        setSelectedId(result[0]?.run_id ?? '')
      })
      .catch((cause: unknown) => {
        if (active) setError(cause instanceof Error ? cause.message : 'Monitoring history could not be loaded.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [])

  const selected = useMemo(() => runs.find((run) => run.run_id === selectedId) ?? runs[0], [runs, selectedId])
  const status = selected?.status?.toUpperCase() ?? 'NO DATA'

  return (
    <main className="monitoring-page">
      <header className="monitoring-header">
        <a className="monitoring-brand" href="/" aria-label="Mizzle home"><span>◉</span> MIZZLE <i>/</i> MODEL OBSERVABILITY</a>
        <a className="monitoring-back" href="/">Back to forecast <span aria-hidden="true">↗</span></a>
      </header>

      <div className="monitoring-content">
        <nav className="monitoring-breadcrumb" aria-label="Breadcrumb"><a href="/">Workspace</a><span>/</span><strong>Monitoring</strong></nav>
        <section className="monitoring-title-row">
          <div>
            <p className="monitoring-eyebrow">MODEL OPERATIONS / LONDON</p>
            <h1>Model monitoring</h1>
            <p className="monitoring-subtitle">A clear view of model quality, drift signals, and evaluation history.</p>
          </div>
          <button className="monitoring-refresh" onClick={() => window.location.reload()}>↻ <span>Refresh</span></button>
        </section>

        {error && <div className="monitoring-error" role="alert">{error}</div>}
        {loading ? (
          <div className="monitoring-empty" role="status">Loading monitoring history…</div>
        ) : !runs.length ? (
          <div className="monitoring-empty">
            <span className="monitoring-empty-mark">◌</span>
            <h2>No monitoring runs yet</h2>
            <p>Run the monitoring pipeline to generate an evaluation and populate this dashboard.</p>
            <code>python -m backend.src.monitoring.pipeline</code>
          </div>
        ) : selected ? (
          <>
            <section className="monitoring-overview" aria-label="Monitoring overview">
              <div className="monitoring-model">
                <span className="monitoring-model-icon">ML</span>
                <div><span className="monitoring-label">ACTIVE EVALUATION</span><strong>London temperature regressor</strong><small>{selected.model_version}</small></div>
              </div>
              <div className="monitoring-status"><span className={`monitoring-status-dot ${status.toLowerCase()}`} /><div><span className="monitoring-label">LATEST STATUS</span><strong>{status}</strong></div></div>
              <div><span className="monitoring-label">LAST EVALUATED</span><strong>{formatTimestamp(selected.recorded_at)}</strong></div>
              <label className="monitoring-run-select"><span className="monitoring-label">VIEW RUN</span><select value={selected.run_id} onChange={(event) => setSelectedId(event.target.value)}>{runs.map((run) => <option key={run.run_id} value={run.run_id}>{formatTimestamp(run.recorded_at)}</option>)}</select></label>
            </section>

            <section className="monitoring-metrics" aria-label="Latest evaluation metrics">
              {metrics.map((metric) => {
                const value = selected[metric.key]
                const percentage = metric.key === 'drifted_column_share' && value !== null ? value * 100 : value
                return <article className="monitoring-card" key={metric.key}><span className="monitoring-label">{metric.label}</span><strong>{formatMetric(percentage, metric.key === 'drifted_column_share' ? 1 : 3)}{percentage === null ? '' : metric.suffix}</strong><small>{metric.key === 'drifted_column_share' ? 'Share of features flagged by drift tests' : 'Latest batch evaluation'}</small></article>
              })}
            </section>

            <section className="monitoring-section">
              <div className="monitoring-section-heading"><div><p className="monitoring-eyebrow">QUALITY OVER TIME</p><h2>Performance trends</h2></div><span className="monitoring-run-count">{runs.length} {runs.length === 1 ? 'run' : 'runs'}</span></div>
              <div className="monitoring-trends">
                {(['mae', 'rmse', 'r2'] as const).map((metric) => <article key={metric}><div className="monitoring-trend-title"><strong>{metric.toUpperCase()}</strong><span>{formatMetric(selected[metric])}</span></div><MetricTrend runs={runs} metric={metric} label={metric.toUpperCase()} /></article>)}
              </div>
            </section>

            <section className="monitoring-section monitoring-history-section">
              <div className="monitoring-section-heading"><div><p className="monitoring-eyebrow">BATCH EVALUATIONS</p><h2>Run history</h2></div><span className="monitoring-run-count">Reference {selected.reference_rows.toLocaleString()} · Current {selected.current_rows.toLocaleString()} rows</span></div>
              <div className="monitoring-table-wrap"><table className="monitoring-table"><thead><tr><th>Run</th><th>Model version</th><th>MAE</th><th>RMSE</th><th>R²</th><th>Drift share</th><th>Status</th></tr></thead><tbody>
                {runs.map((run) => <tr key={run.run_id} className={run.run_id === selected.run_id ? 'selected' : ''} onClick={() => setSelectedId(run.run_id)} tabIndex={0} onKeyDown={(event) => { if (event.key === 'Enter' || event.key === ' ') setSelectedId(run.run_id) }}>
                  <td>{formatTimestamp(run.recorded_at)}</td><td className="monitoring-version">{run.model_version}</td><td>{formatMetric(run.mae)}</td><td>{formatMetric(run.rmse)}</td><td>{formatMetric(run.r2)}</td><td>{formatMetric(run.drifted_column_share === null ? null : run.drifted_column_share * 100, 1)}%</td><td><span className={`monitoring-pill ${run.status.toLowerCase()}`}>{run.status}</span></td>
                </tr>)}
              </tbody></table></div>
            </section>

            <section className="monitoring-notes">
              <div><span className="monitoring-label">DATA SOURCE</span><strong>{selected.data_source}</strong></div>
              <div><span className="monitoring-label">REVIEW NOTES</span>{selected.alerts.length ? <ul>{selected.alerts.map((alert, index) => <li key={index}>{alert}</li>)}</ul> : <strong>No review warnings for this run.</strong>}</div>
            </section>
          </>
        ) : null}
        <footer className="monitoring-footer">Mizzle · London weather model observability</footer>
      </div>
    </main>
  )
}

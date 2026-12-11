import type { MonitoringRun } from '../../lib/monitoring'

export function MetricTrend({ runs, metric, label }: { runs: MonitoringRun[]; metric: 'mae' | 'rmse' | 'r2'; label: string }) {
  const points = [...runs].reverse().flatMap((run, index) => {
    const value = run[metric]
    return value === null || !Number.isFinite(value) ? [] : [{ x: index, y: value }]
  })

  if (points.length < 2) {
    return <div className="monitoring-chart-empty">Two or more recorded runs are needed to show a trend.</div>
  }

  const min = Math.min(...points.map((point) => point.y))
  const max = Math.max(...points.map((point) => point.y))
  const range = max - min || 1
  const width = 560
  const height = 140
  const coords = points.map((point, index) => {
    const x = points.length === 1 ? width / 2 : (index / (points.length - 1)) * width
    const y = height - ((point.y - min) / range) * (height - 24) - 12
    return `${x},${y}`
  })

  return (
    <figure className="monitoring-chart" aria-label={`${label} trend across recorded monitoring runs`}>
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-hidden="true">
        <line x1="0" y1={height - 1} x2={width} y2={height - 1} />
        <polyline points={coords.join(' ')} />
        {coords.map((point, index) => {
          const [cx, cy] = point.split(',')
          return <circle key={index} cx={cx} cy={cy} r="4" />
        })}
      </svg>
      <figcaption><span>{formatAxis(min)}</span><span>{formatAxis(max)}</span></figcaption>
    </figure>
  )
}

function formatAxis(value: number): string {
  return value.toFixed(2)
}

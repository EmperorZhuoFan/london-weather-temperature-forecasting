export interface MonitoringRun {
  run_id: string
  recorded_at: string
  model_version: string
  data_source: string
  reference_rows: number
  current_rows: number
  drifted_column_share: number | null
  mae: number | null
  rmse: number | null
  r2: number | null
  status: string
  alerts: string[]
}

export async function getMonitoringRuns(): Promise<MonitoringRun[]> {
  const apiUrl = import.meta.env.VITE_API_URL ?? ''
  const response = await fetch(`${apiUrl}/api/monitoring/runs?limit=50`)
  const body: unknown = await response.json()
  if (!response.ok) {
    const detail =
      typeof body === 'object' && body !== null && 'detail' in body && typeof body.detail === 'string'
        ? body.detail
        : `Monitoring history request failed (${response.status}).`
    throw new Error(detail)
  }
  if (!Array.isArray(body)) {
    throw new Error('Monitoring history returned an invalid response.')
  }
  return body as MonitoringRun[]
}

export function formatTimestamp(value: string): string {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString()
}

export function formatMetric(value: number | null, digits = 3): string {
  return value === null || !Number.isFinite(value) ? '—' : value.toFixed(digits)
}

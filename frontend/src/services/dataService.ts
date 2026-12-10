import type { DashboardSnapshot } from '../types/intelligence'

export async function fetchDashboardSnapshot(): Promise<DashboardSnapshot> {
  const res = await fetch(`./data/dashboard_snapshot.json?t=${Date.now()}`)
  if (!res.ok) {
    throw new Error(`无法加载统计快照 (HTTP ${res.status})，请先运行 scripts/generate_analytics.py`)
  }
  return res.json()
}

export function downloadCsv(filename: string, headers: string[], rows: Array<Array<string | number | null | undefined>>): void {
  const escapeCell = (val: string | number | null | undefined) => {
    if (val === null || val === undefined) return ''
    const str = String(val)
    if (/[",\r\n]/.test(str)) {
      return `"${str.replace(/"/g, '""')}"`
    }
    return str
  }
  const csvContent =
    '\uFEFF' +
    [headers.map(escapeCell).join(','), ...rows.map((r) => r.map(escapeCell).join(','))].join('\r\n')
  const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}

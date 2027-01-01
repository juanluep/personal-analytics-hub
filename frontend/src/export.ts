/** Exportación personal CSV/JSON (F10): nunca compartida por defecto. */

export function downloadBlob(content: string, filename: string, mime: string): void {
  const blob = new Blob([content], { type: mime })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}

export function exportRowsCsv(filename: string, headers: string[], rows: (string | number | null)[][]): void {
  const escape = (value: string | number | null) => {
    const text = value === null || value === undefined ? '' : String(value)
    return /[",\n;]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text
  }
  const csv = [headers, ...rows].map((row) => row.map(escape).join(';')).join('\n')
  // BOM para que Excel abra UTF-8 correctamente
  downloadBlob('\ufeff' + csv, filename, 'text/csv;charset=utf-8')
}

export function exportJson(filename: string, payload: unknown): void {
  downloadBlob(JSON.stringify(payload, null, 2), filename, 'application/json')
}

import { toPng } from 'html-to-image'

type Cell = string | number | boolean | null | undefined

function csvCell(value: Cell): string {
  if (value === null || value === undefined) return ''
  const text = String(value)
  return /[",\n\r]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text
}

function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.append(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

/** Save rows (first row = header) as a CSV file. */
export function downloadCsvRows(rows: readonly (readonly Cell[])[], filename: string): void {
  const text = rows.map((row) => row.map(csvCell).join(',')).join('\n')
  saveBlob(new Blob([`${text}\n`], { type: 'text/csv;charset=utf-8' }), filename)
}

/** Save a chart card (any element) as a PNG on the page background. */
export async function downloadChartPng(
  node: HTMLElement | SVGElement | null,
  filename: string,
): Promise<void> {
  if (!node) return
  const url = await toPng(node as HTMLElement, { backgroundColor: '#191a1e', pixelRatio: 2 })
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
}

import { useState } from 'react'
import { API_ROOT } from '../services/api'
import { Button } from './Button'

export interface PdfSummaryBody {
  page: 'macro' | 'ligand'
  pdb_path: string
  dcd_path?: string | null
  ligand?: string
  charge?: number | null
  stride?: number
  ph?: number
}

/** Name from the server's Content-Disposition header, or a fallback. */
function fileName(res: Response, fallback: string): string {
  const m = /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') ?? '')
  return m?.[1] ?? fallback
}

/**
 * "Download PDF summary": asks the server for the page's PDF (same layout
 * as the master summary) and saves it. The server recomputes every block,
 * so this takes a few seconds.
 */
export function PdfSummaryButton({
  body,
  disabled,
  disabledReason,
}: {
  body: PdfSummaryBody
  disabled?: boolean
  disabledReason?: string
}) {
  const [busy, setBusy] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  const download = async () => {
    setBusy(true)
    setProblem(null)
    try {
      const res = await fetch(`${API_ROOT}/api/summary/page_pdf`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      if (!res.ok) {
        const payload = (await res.json().catch(() => null)) as { detail?: unknown } | null
        throw new Error(
          typeof payload?.detail === 'string'
            ? payload.detail
            : `The server answered ${res.status}.`,
        )
      }
      const url = URL.createObjectURL(await res.blob())
      const a = document.createElement('a')
      a.href = url
      a.download = fileName(res, `VerdantMol_${body.page}_summary.pdf`)
      a.click()
      setTimeout(() => URL.revokeObjectURL(url), 10_000)
    } catch (e) {
      setProblem(
        e instanceof TypeError
          ? 'The VerdantMol server is not reachable. Is ./start.sh running?'
          : e instanceof Error
            ? e.message
            : String(e),
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex flex-col items-end gap-1">
      <Button
        variant="secondary"
        size="sm"
        disabled={disabled || busy}
        title={disabled ? disabledReason : 'Same layout as the master summary PDF'}
        onClick={() => void download()}
      >
        {busy ? 'Preparing PDF…' : '↓ Download PDF summary'}
      </Button>
      {problem && (
        <div className="max-w-[320px] text-right text-[11px] text-alert-ink">{problem}</div>
      )}
    </div>
  )
}

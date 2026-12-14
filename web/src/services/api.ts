/**
 * Typed calls to the VerdantMol API. Every request goes through `request`,
 * which turns a FastAPI error body ({detail}) into an Error with that text.
 */

/** Prefix for API paths. Empty: Vite proxies /api to the server. */
export const API_ROOT: string = import.meta.env.VITE_API_ROOT ?? ''

function messageFrom(detail: unknown, status: number): string {
  if (typeof detail === 'string' && detail) return detail
  if (Array.isArray(detail)) {
    return detail
      .map((d) => (d && typeof d === 'object' && 'msg' in d ? String(d.msg) : String(d)))
      .join('; ')
  }
  return `The server answered ${status}.`
}

export async function request<T>(
  path: string,
  body?: unknown,
  method?: 'GET' | 'POST',
): Promise<T> {
  const verb = method ?? (body === undefined ? 'GET' : 'POST')
  let res: Response
  try {
    res = await fetch(`${API_ROOT}${path}`, {
      method: verb,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new Error('The VerdantMol server is not reachable. Is ./start.sh running?')
  }
  if (!res.ok) {
    const payload = (await res.json().catch(() => null)) as { detail?: unknown } | null
    throw new Error(messageFrom(payload?.detail, res.status))
  }
  return (await res.json()) as T
}

/* ── Files ───────────────────────────────────────────────────────── */

export interface Place {
  id: string
  label: string
  path: string
}

export interface FolderEntry {
  name: string
  path: string
  is_dir: boolean
  ext: string
  size: number | null
}

export interface FolderListing {
  path: string
  parent: string | null
  entries: FolderEntry[]
}

export const files = {
  places: () => request<{ places: Place[]; outputs: string }>('/api/files/places'),
  list: (path: string) =>
    request<FolderListing>(`/api/files/list?path=${encodeURIComponent(path)}`),
  outputUrl: (path: string) => `${API_ROOT}/api/files/output?path=${encodeURIComponent(path)}`,
}

/* ── Loaded system ───────────────────────────────────────────────── */

export interface SystemSummary {
  topology: string
  trajectory: string | null
  n_frames: number
  n_atoms: number
  n_residues: number
  kind: 'protein' | 'nucleic' | 'protein + nucleic' | 'other'
  protein_residues: number
  nucleic_residues: number
  macro_chains: number
  water_residues: number
  ligands: { resname: string; count: number }[]
  ions: { resname: string; count: number; label: string }[]
}

export const system = {
  open: (topology: string, trajectory: string | null) =>
    request<SystemSummary>('/api/system/open', { topology, trajectory }),
}

/* ── Background tasks ────────────────────────────────────────────── */

export interface TaskState<T> {
  id: string
  state: 'queued' | 'running' | 'succeeded' | 'failed'
  result?: T
  error?: string
  /** Only tools that report progress (the master summary) fill this. */
  progress?: Record<string, unknown>
}

export const tasks = {
  start: (tool: string, params: Record<string, unknown>) =>
    request<{ id: string }>(`/api/tasks/${encodeURIComponent(tool)}`, params),
  state: <T>(id: string) => request<TaskState<T>>(`/api/tasks/${encodeURIComponent(id)}`),
}

/* ── Master summary ──────────────────────────────────────────────── */

export interface SummaryItemState {
  tool: string
  label: string
  group: string
  state: 'queued' | 'running' | 'done' | 'failed'
  error: string | null
  seconds: number | null
  n_charts: number
}

export interface SummaryProgress {
  stage: 'analyses' | 'pdf' | 'done'
  folder: string
  items: SummaryItemState[]
}

export interface SummaryResult {
  folder: string
  pdf: string
  pages: number
  items: SummaryItemState[]
  n_failed: number
  csv: boolean
  png: boolean
}

export interface SummaryCheck {
  problems: Record<string, string>
  folder_problem: string | null
  folder: string
}

export const summary = {
  analyses: () =>
    request<{
      analyses: { id: string; label: string; group: string }[]
      default_output_dir: string
      default_folder_name: string
    }>('/api/summary/analyses'),
  check: (body: Record<string, unknown>) => request<SummaryCheck>('/api/summary/check', body),
  fileUrl: (path: string) => `${API_ROOT}/api/summary/file?path=${encodeURIComponent(path)}`,
  reveal: (path: string) => request<{ ok: boolean }>('/api/summary/reveal', { path }),
}

/* ── MDConvert ───────────────────────────────────────────────────── */

export interface ConvertRequest {
  topology: string
  trajectory: string | null
  format: string
  output_name: string
  stride: number
  start: number
  stop: number | null
  selection: string
}

export interface ConvertResult {
  output_path: string
  output_name: string
  n_frames: number
  n_atoms: number
  size_mb: number
}

export const mdconvert = {
  run: (body: ConvertRequest) => request<ConvertResult>('/api/mdconvert', body),
}

/* ── CatDCD ──────────────────────────────────────────────────────── */

export interface CatDcdPlatform {
  id: string
  label: string
  available: boolean
  runnable: boolean
  reason: string
  binary: string | null
}

export interface CatDcdFileInfo {
  path: string
  name: string
  n_frames: number
  n_atoms: number
}

export interface CatDcdRunRequest {
  inputs: string[]
  first: number | null
  last: number | null
  stride: number
  pdb_path: string | null
  atom_selection: string
  atom_indices: number[]
  output_name: string
  platform: string | null
  engine: string
  input_type: string
  output_type: string
}

export interface CatDcdRunResult {
  output_path: string
  output_name: string
  n_frames: number
  n_atoms: number
  size_mb: number
  engine: string
  command: string | null
  log?: string
}

export const catdcdPlatforms = () =>
  request<{ detected: string; bin_dir: string; platforms: CatDcdPlatform[] }>(
    '/api/catdcd/platforms',
  )

export const catdcdInfo = (inputs: string[]) =>
  request<{ files: CatDcdFileInfo[]; total_frames: number }>('/api/catdcd/info', { inputs })

export const catdcdRun = (body: CatDcdRunRequest) =>
  request<CatDcdRunResult>('/api/catdcd/run', body)

/* ── "How can I help?" assistant ─────────────────────────────────── */

export type AssistantProvider = 'rules' | 'local' | 'openai_compatible' | 'anthropic' | 'gemini'

/** What the assistant is told about the loaded system: counts and names only. */
export interface AssistantFacts {
  loaded: boolean
  protein_residues: number
  nucleic_residues: number
  ligands: string[]
  water_residues: number
  ions: number
  n_frames: number
}

export interface LocalModelStatus {
  name: string
  file: string
  size: number
  licence: string
  licence_url: string
  card_url: string
  source: string
  folder: string
  runtime_installed: boolean
  model_installed: boolean
  downloading: boolean
}

export interface AssistantSettings {
  provider: AssistantProvider
  anthropic: { key: string | null; model: string }
  gemini: { key: string | null; model: string }
  openai_compatible: { url: string; model: string; key: string | null; local: boolean }
  local: LocalModelStatus
  leaves_machine: Record<AssistantProvider, boolean>
  config_file: string
}

export interface AssistantSuggestion {
  tool: string
  label: string
  /** analysis | viewer | macro | ligand | md | convert */
  place: string
  where: string
  why: string
  in_summary: boolean
}

export interface AssistantAnswer {
  answer: string
  suggestions: AssistantSuggestion[]
  dropped: string[]
  provider: AssistantProvider
  provider_label: string
  left_machine: boolean
  seconds: number
}

export const assistant = {
  settings: () => request<AssistantSettings>('/api/assistant/settings'),
  save: (update: Record<string, string>) =>
    request<AssistantSettings>('/api/assistant/settings', update),
  preview: (question: string, facts: AssistantFacts | null) =>
    request<{ system: string; user: string }>('/api/assistant/preview', { question, facts }),
  cancel: () => request<{ ok: boolean }>('/api/assistant/cancel', {}),
  deleteModel: () => request<AssistantSettings>('/api/assistant/delete_model', {}),
}

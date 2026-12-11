import { useLocation, useNavigate } from 'react-router-dom'
import { APP_NAME } from '../brand'
import { useStore } from '../state/session'
import { MODULES, moduleEntryPath, moduleForPath } from './modules'

const fileName = (path: string) => path.split(/[\\/]/).pop() ?? path

/** Logo, module switcher and (in Simulation Analysis) the loaded file names. */
export function TopBar() {
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const { session, setAppMode } = useStore()
  const current = moduleForPath(pathname)
  const showFiles = session !== null && !pathname.endsWith('/load')

  return (
    <header className="h-[60px] shrink-0 flex items-center gap-7 px-6 bg-bg border-b border-border">
      <button
        type="button"
        aria-label="Return to the start page"
        onClick={() => navigate('/')}
        className="flex items-center gap-2.5 bg-transparent border-0 p-0 text-text"
      >
        <img src="/logo.svg" alt="" className="w-[26px] h-[26px]" />
        <span className="font-display text-[17px] font-semibold">{APP_NAME}</span>
      </button>

      <nav
        aria-label="Modules"
        className="flex gap-1 p-[3px] rounded-xl bg-surface border border-border"
      >
        {MODULES.map((m) => {
          const on = m.id === current
          return (
            <button
              key={m.id}
              type="button"
              onClick={() => {
                setAppMode(m.id)
                navigate(moduleEntryPath(m.id, { hasSession: !!session?.pdbPath }))
              }}
              className={`px-4 py-[7px] rounded-lg border-0 text-[13px] font-medium transition-colors ${
                on ? 'bg-accent text-white' : 'bg-transparent text-text-3 hover:text-text'
              }`}
            >
              {m.label}
            </button>
          )
        })}
      </nav>

      {showFiles && (
        <div className="ml-auto flex items-center gap-2 font-mono text-[12px] min-w-0">
          <span
            title={session.pdbPath}
            className="px-2.5 py-1 rounded-full bg-surface border border-border text-text truncate max-w-[260px]"
          >
            {fileName(session.pdbPath)}
          </span>
          {session.dcdPath && (
            <span
              title={session.dcdPath}
              className="px-2.5 py-1 rounded-full bg-surface border border-leaf/40 text-leaf truncate max-w-[260px]"
            >
              {fileName(session.dcdPath)}
            </span>
          )}
        </div>
      )}
    </header>
  )
}

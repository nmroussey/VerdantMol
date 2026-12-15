import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { APP_NAME } from '../brand'
import { MODULES, moduleEntryPath } from '../shell/modules'
import { useStore } from '../state/session'

/** Faint hexagon lattice behind the brand half of the landing. */
function Lattice() {
  return (
    <svg
      className="absolute inset-0 w-full h-full opacity-[0.16] pointer-events-none"
      viewBox="0 0 600 800"
      preserveAspectRatio="xMidYMid slice"
      aria-hidden="true"
    >
      <g fill="none" stroke="#5CC25C" strokeWidth="1.2">
        <path d="M80 120l52 30v60l-52 30-52-30v-60zM132 210l52 30v60l-52 30-52-30v-60zM236 210l52 30v60l-52 30-52-30v-60zM184 300l52 30v60l-52 30-52-30v-60zM340 390l52 30v60l-52 30-52-30v-60zM288 480l52 30v60l-52 30-52-30v-60zM392 480l52 30v60l-52 30-52-30v-60zM444 570l52 30v60l-52 30-52-30v-60zM236 390l52-30M392 480l-52-30" />
      </g>
      <g fill="#5CC25C">
        <circle cx="132" cy="210" r="4" />
        <circle cx="236" cy="300" r="4" />
        <circle cx="340" cy="450" r="4" />
        <circle cx="444" cy="570" r="4" />
      </g>
    </svg>
  )
}

export function HomePage() {
  const navigate = useNavigate()
  const { setAppMode, session } = useStore()
  const [open, setOpen] = useState(false)

  return (
    <div className="grid grid-cols-2 h-screen overflow-hidden bg-base">
      <section
        className="relative flex flex-col justify-between px-16 py-14 overflow-hidden"
        style={{
          background:
            'radial-gradient(120% 90% at 0% 100%, rgba(34,139,34,0.28), transparent 60%), var(--color-base)',
        }}
      >
        <Lattice />
        <div className="relative flex items-center gap-3 font-display text-[18px] font-semibold">
          <img src="/logo.svg" alt="" className="w-[30px] h-[30px]" />
          {APP_NAME}
        </div>
        <div className="relative">
          <h1 className="font-display text-[clamp(48px,5.4vw,76px)] leading-none font-bold tracking-[-2px]">
            Molecules,
            <br />
            <span className="text-[#5CC25C]">made workable.</span>
          </h1>
          <p className="mt-5 max-w-[420px] text-[17px] leading-[1.5] text-ink-muted">
            Set up OpenMM runs, analyze simulations, and convert files, all on your own machine.
          </p>
          <p className="mt-3 max-w-[420px] text-[15px] leading-[1.5] text-ink-muted">
            VerdantMol is an open source simulation analysis and scientific education tool.
          </p>
        </div>
        <div className="relative flex gap-5 font-mono text-[12px] text-ink-muted">
          <span className="flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-[#5CC25C]" />
            Local workbench
          </span>
          <span>v0.1</span>
        </div>
      </section>

      <section className="flex flex-col justify-center gap-3.5 px-16 bg-card border-l border-line">
        {!open ? (
          <button
            type="button"
            onClick={() => setOpen(true)}
            className="self-start inline-flex items-center gap-3 px-[30px] py-[18px] rounded-full border-0 bg-forest text-white font-display text-[18px] font-semibold cursor-pointer shadow-[0_0_0_6px_rgba(34,139,34,0.18)] transition-transform duration-150 hover:translate-x-1"
          >
            Select a module <span aria-hidden="true">→</span>
          </button>
        ) : (
          <div className="font-mono text-[12px] tracking-[1px] uppercase text-ink-muted">
            Choose a module
          </div>
        )}
        {open &&
          MODULES.map((m, i) => (
            <button
              key={m.id}
              type="button"
              onClick={() => {
                setAppMode(m.id)
                navigate(moduleEntryPath(m.id, { hasSession: !!session?.dcdPath }))
              }}
              style={{ animationDelay: `${i * 60}ms` }}
              className="vm-slide-in grid grid-cols-[52px_1fr_24px] items-center gap-[18px] px-[22px] py-5 rounded-[14px] bg-card-raised border border-line text-left cursor-pointer transition-colors hover:border-forest"
            >
              <span
                className="w-[52px] h-[52px] rounded-xl grid place-items-center"
                style={{ background: m.tint, color: m.color }}
              >
                {m.icon}
              </span>
              <span>
                <span className="block font-display text-[19px] font-semibold text-ink">
                  {m.label}
                </span>
                <span className="block text-[13.5px] text-ink-muted">{m.summary}</span>
              </span>
              <span className="text-[20px] text-ink-muted" aria-hidden="true">
                ›
              </span>
            </button>
          ))}
      </section>
    </div>
  )
}

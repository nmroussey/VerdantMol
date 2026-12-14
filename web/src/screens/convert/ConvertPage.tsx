import { useState } from 'react'
import { PageFrame } from '../../shell/PageFrame'
import { FileBrowser as FsBrowser } from '../../files/FileBrowser'
import { CatDcdPanel } from './CatDcdPanel'
import { MdConvertPanel } from './MdConvertPanel'

type Tab = 'mdconvert' | 'catdcd'

// Trajectory inputs MDTraj can read with a PDB topology (MDConvert).
const MDCONVERT_TRAJ_EXTS = ['dcd', 'xtc', 'trr', 'nc', 'netcdf', 'h5', 'mdcrd', 'crd', 'lammpstrj', 'xyz', 'gro']

/** Converter module: a file browser on the left and two tools on the
 *  right, MDConvert (format conversion) and CatDCD (join/slice/strip). */
export function ConvertPage() {
  const [tab, setTab] = useState<Tab>('mdconvert')
  const [pdbPath, setPdbPath] = useState('')
  const [trajPath, setTrajPath] = useState('')
  const [dcdInputs, setDcdInputs] = useState<string[]>([])

  const pickTrajectory = (path: string) => {
    if (tab === 'catdcd') {
      setDcdInputs((prev) => (prev.includes(path) ? prev : [...prev, path]))
    } else {
      setTrajPath(path)
    }
  }

  return (
    <PageFrame
      title="File Converter"
      noTabs
      returnTo="/"
      tabsExtra={[
        {
          id: 'mdconvert',
          label: 'MDConvert',
          active: tab === 'mdconvert',
          onClick: () => setTab('mdconvert'),
        },
        {
          id: 'catdcd',
          label: 'CatDCD',
          active: tab === 'catdcd',
          onClick: () => setTab('catdcd'),
        },
      ]}
    >
      <div className="flex gap-5 h-full min-h-0">
        <div className="w-[420px] shrink-0 flex flex-col gap-3 min-h-0">
          <div className="bg-card border border-line rounded-xl p-4 text-[13px] flex flex-col gap-1.5">
            <div className="font-display text-[14px] font-semibold text-ink mb-1">Files</div>
            <div className="flex gap-2">
              <span className="text-ink-muted w-[84px] shrink-0">Topology</span>
              <span className="font-mono text-[12px] truncate" title={pdbPath}>
                {pdbPath ? pdbPath.split('/').pop() : '—'}
              </span>
            </div>
            {tab === 'mdconvert' ? (
              <div className="flex gap-2">
                <span className="text-ink-muted w-[84px] shrink-0">Trajectory</span>
                <span className="font-mono text-[12px] truncate" title={trajPath}>
                  {trajPath ? trajPath.split('/').pop() : '—'}
                </span>
              </div>
            ) : (
              <div className="flex gap-2">
                <span className="text-ink-muted w-[84px] shrink-0">DCDs</span>
                <span className="text-[12px]">{dcdInputs.length} added</span>
              </div>
            )}
          </div>
          <div className="flex-1 min-h-0 overflow-hidden">
            <FsBrowser
              onTopology={setPdbPath}
              onTrajectory={pickTrajectory}
              topologyPath={pdbPath}
              trajectoryPath={tab === 'mdconvert' ? trajPath : undefined}
              trajExts={tab === 'mdconvert' ? MDCONVERT_TRAJ_EXTS : ['dcd']}
            />
          </div>
        </div>
        <div className="flex-1 min-w-0 overflow-y-auto">
          <div className="max-w-[820px]">
            {tab === 'mdconvert' ? (
              <MdConvertPanel pdbPath={pdbPath} inputPath={trajPath} />
            ) : (
              <CatDcdPanel inputs={dcdInputs} onInputsChange={setDcdInputs} pdbPath={pdbPath} />
            )}
          </div>
        </div>
      </div>
    </PageFrame>
  )
}

import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { ConvertPage } from './screens/convert/ConvertPage'
import { HomePage } from './screens/HomePage'
import { MdSetupPage } from './screens/md/MdSetupPage'
import { AnalysisScreen } from './screens/simulation/AnalysisScreen'
import { LoadScreen } from './screens/simulation/LoadScreen'
import { RequireSystem } from './screens/simulation/RequireSystem'
import { ViewerScreen } from './screens/simulation/ViewerScreen'

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/md" element={<MdSetupPage />} />
        <Route path="/convert" element={<ConvertPage />} />
        <Route path="/simulation" element={<Navigate to="/simulation/load" replace />} />
        <Route path="/simulation/load" element={<LoadScreen />} />
        <Route
          path="/simulation/viewer"
          element={
            <RequireSystem active="viewer">
              <ViewerScreen />
            </RequireSystem>
          }
        />
        {/* Old System information links open its tabs on the Analysis page. */}
        <Route
          path="/simulation/macro"
          element={
            <RequireSystem active="analysis">
              <AnalysisScreen initialTool="macro" />
            </RequireSystem>
          }
        />
        <Route
          path="/simulation/ligand"
          element={
            <RequireSystem active="analysis">
              <AnalysisScreen initialTool="ligand_info" />
            </RequireSystem>
          }
        />
        <Route
          path="/simulation/analysis"
          element={
            <RequireSystem active="analysis">
              <AnalysisScreen />
            </RequireSystem>
          }
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  )
}

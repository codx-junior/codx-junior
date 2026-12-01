import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AppProvider } from './context/AppContext'
import { Shell } from './components/Shell'
import { ExecutivePage } from './pages/ExecutivePage'
import { PortfolioPage } from './pages/PortfolioPage'
import { DeliveryPage } from './pages/DeliveryPage'
import { GovernancePage } from './pages/GovernancePage'
import { OperationsPage } from './pages/OperationsPage'
import { StudioPage } from './pages/StudioPage'
import { MeetingsPage } from './pages/MeetingsPage'

export default function App() {
  return (
    <AppProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Shell />}>
            <Route index element={<ExecutivePage />} />
            <Route path="portfolio" element={<PortfolioPage />} />
            <Route path="delivery" element={<DeliveryPage />} />
            <Route path="governance" element={<GovernancePage />} />
            <Route path="operations" element={<OperationsPage />} />
            <Route path="studio" element={<StudioPage />} />
            <Route path="meetings" element={<MeetingsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AppProvider>
  )
}

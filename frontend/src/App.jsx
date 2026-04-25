import { BrowserRouter, Routes, Route } from 'react-router-dom'
import { AuthProvider } from './contexts/AuthContext'
import { UserProvider } from './context/UserContext'
import ProtectedRoute from './components/ProtectedRoute'
import Sidebar from './components/Sidebar'
import Topbar from './components/Topbar'
import Dashboard from './pages/Dashboard'
import Incidents from './pages/Incidents'
import IncidentDetail from './pages/IncidentDetail'
import Services from './pages/Services'
import Teams from './pages/Teams'
import Analytics from './pages/Analytics'
import Members from './pages/Members'
import LoginPage from './pages/LoginPage'
import RegisterPage from './pages/RegisterPage'

// ---------------------------------------------------------------------------
// AppLayout — the authenticated shell: sidebar + topbar + inner routes
// ---------------------------------------------------------------------------
function AppLayout() {
  return (
    <div className="flex min-h-screen bg-gray-50">
      <Sidebar />
      <div className="flex-1 flex flex-col min-w-0">
        <Topbar />
        <main className="flex-1 overflow-auto">
          <Routes>
            <Route path="/"            element={<Dashboard />} />
            <Route path="/incidents"   element={<Incidents />} />
            <Route path="/incidents/:id" element={<IncidentDetail />} />
            <Route path="/services"    element={<Services />} />
            <Route path="/teams"       element={<Teams />} />
            <Route path="/analytics"   element={<Analytics />} />
            <Route path="/people"      element={<Members />} />
          </Routes>
        </main>
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// App root
// ---------------------------------------------------------------------------
export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <UserProvider>
          <Routes>
            {/* Public routes — no sidebar/topbar */}
            <Route path="/login"    element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />

            {/* Protected routes — wrapped in auth guard */}
            <Route path="/*" element={
              <ProtectedRoute>
                <AppLayout />
              </ProtectedRoute>
            } />
          </Routes>
        </UserProvider>
      </AuthProvider>
    </BrowserRouter>
  )
}

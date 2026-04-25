import { NavLink } from 'react-router-dom'
import { LayoutDashboard, AlertTriangle, Server, Users, BarChart2, UserCog, LogOut, FlaskConical } from 'lucide-react'
import { useUser, ROLE_LABELS, ROLE_COLORS } from '../context/UserContext'
import { useAuth } from '../contexts/AuthContext'

export default function Sidebar() {
  const { currentUser, currentTeamName, currentDeptName } = useUser()
  const { user, logout, devMode, toggleDevMode } = useAuth()

  const nav = [
    { to: '/',          icon: LayoutDashboard, label: 'Dashboard', end: true },
    { to: '/incidents', icon: AlertTriangle,   label: 'Incidents' },
    { to: '/services',  icon: Server,          label: 'Services' },
    { to: '/teams',     icon: Users,           label: 'Teams' },
    { to: '/analytics', icon: BarChart2,       label: 'Analytics' },
    { to: '/people',    icon: UserCog,         label: 'People' },
  ]

  return (
    <aside className="w-56 shrink-0 flex flex-col h-screen sticky top-0 bg-[#0d1117] border-r border-white/5">
      {/* Logo */}
      <div className="px-5 py-5 border-b border-white/5">
        <div className="flex items-center gap-2.5">
          <div className="w-7 h-7 rounded-lg bg-green-500 flex items-center justify-center shrink-0">
            <AlertTriangle className="w-4 h-4 text-white" />
          </div>
          <div>
            <h1 className="text-sm font-semibold text-white leading-tight">PostMortem</h1>
            <p className="text-[10px] text-white/40 leading-tight">Incident Intelligence</p>
          </div>
        </div>
      </div>

      {/* Nav */}
      <nav className="flex-1 px-3 py-4 space-y-0.5">
        {nav.map(({ to, icon: Icon, label, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            className={({ isActive }) =>
              `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-green-500/10 text-green-400 border border-green-500/20'
                  : 'text-white/50 hover:text-white/80 hover:bg-white/5'
              }`
            }
          >
            <Icon className="w-4 h-4 shrink-0" />
            {label}
          </NavLink>
        ))}
      </nav>

      {/* Footer: user info + dev mode + logout */}
      <div className="px-3 pb-4 border-t border-white/5 pt-3 space-y-2">
        {/* Current user info */}
        {currentUser && (
          <div className="bg-white/5 rounded-lg px-3 py-2.5">
            <div className="flex items-center justify-between gap-1 mb-0.5">
              <span className="text-xs font-medium text-white/80 truncate">{currentUser.full_name}</span>
              <span className={`text-[10px] px-1.5 py-0.5 rounded-full font-semibold shrink-0 ${
                ROLE_COLORS[currentUser.role] ?? 'bg-gray-100 text-gray-600'
              }`}>
                {ROLE_LABELS[currentUser.role] ?? currentUser.role}
              </span>
            </div>
            {currentDeptName && (
              <p className="text-[11px] text-white/40 truncate">{currentDeptName}</p>
            )}
            {currentTeamName && (
              <p className="text-[11px] text-white/30 truncate">{currentTeamName}</p>
            )}
          </div>
        )}

        {/* Dev mode toggle — admin only */}
        {user?.role === 'admin' && <button
          onClick={toggleDevMode}
          title="Toggle dev mode user switcher"
          className={`w-full flex items-center gap-2 px-3 py-2 rounded-lg text-xs font-medium transition-colors ${
            devMode
              ? 'bg-amber-500/15 text-amber-400 border border-amber-500/20'
              : 'text-white/30 hover:text-white/60 hover:bg-white/5'
          }`}
        >
          <FlaskConical className="w-3.5 h-3.5 shrink-0" />
          Dev Mode {devMode ? 'ON' : 'OFF'}
        </button>}

        {/* Logout */}
        <button
          onClick={logout}
          className="w-full flex items-center gap-2 px-3 py-2 rounded-lg text-xs font-medium text-white/30 hover:text-red-400 hover:bg-red-500/10 transition-colors"
        >
          <LogOut className="w-3.5 h-3.5 shrink-0" />
          Sign out
        </button>
      </div>
    </aside>
  )
}

import { useLocation } from 'react-router-dom'
import { ChevronDown, ChevronRight } from 'lucide-react'
import { useUser, ROLE_LABELS, ROLE_COLORS } from '../context/UserContext'
import { useAuth } from '../contexts/AuthContext'

const ROUTE_LABELS = {
  '/':             'Dashboard',
  '/departments':  'Departments',
  '/incidents':    'Incidents',
  '/services':     'Services',
  '/teams':        'Teams',
  '/analytics':    'Analytics',
  '/people':       'People',
}

export default function Topbar() {
  const { pathname } = useLocation()
  const { currentUser, setCurrentUser, users, departments, teamsMap, toast } = useUser()
  const { devMode } = useAuth()

  const pageLabel = ROUTE_LABELS[pathname] ?? (pathname.startsWith('/incidents/') ? 'Incident Detail' : 'Page')
  const isDetail = pathname.startsWith('/incidents/') && pathname !== '/incidents'

  // Build grouped options: Department → Team → users
  const grouped = []

  const adminUsers = users.filter(u => u.role === 'admin')
  if (adminUsers.length) {
    grouped.push({ label: 'Administration', users: adminUsers })
  }

  departments.forEach(dept => {
    const mgr = users.filter(u => u.role === 'manager' && u.department_name === dept.department_name)
    const teamMembers = users.filter(
      u => u.role !== 'admin' && u.role !== 'manager' && u.department_name === dept.department_name
    )
    if (mgr.length || teamMembers.length) {
      grouped.push({ label: dept.department_name, users: [...mgr, ...teamMembers] })
    }
  })

  const coveredIds = new Set(grouped.flatMap(g => g.users.map(u => u.user_id)))
  const uncovered = users.filter(u => !coveredIds.has(u.user_id))
  if (uncovered.length) {
    grouped.push({ label: 'Other', users: uncovered })
  }

  return (
    <header className="h-14 bg-white border-b border-gray-200 px-6 flex items-center justify-between shrink-0 sticky top-0 z-30">
      {/* Breadcrumb */}
      <nav className="flex items-center gap-1.5 text-sm">
        <span className="text-gray-400">PostMortem</span>
        <ChevronRight className="w-3.5 h-3.5 text-gray-300" />
        {isDetail ? (
          <>
            <a href="/incidents" className="text-gray-500 hover:text-gray-700 transition-colors">Incidents</a>
            <ChevronRight className="w-3.5 h-3.5 text-gray-300" />
            <span className="text-gray-900 font-medium">Detail</span>
          </>
        ) : (
          <span className="text-gray-900 font-medium">{pageLabel}</span>
        )}
      </nav>

      {/* Right side: toast + user switcher (dev mode only) */}
      <div className="flex items-center gap-3">
        {/* Permission-denied toast */}
        {toast && (
          <div className={`flex items-center gap-2 text-xs px-3 py-1.5 rounded-lg font-medium ${
            toast.type === 'error'
              ? 'bg-red-50 text-red-700 border border-red-200'
              : 'bg-green-50 text-green-700 border border-green-200'
          }`}>
            <span>{toast.msg}</span>
          </div>
        )}

        {/* User switcher — only visible in Dev Mode */}
        {devMode && (
          <>
            <span className="text-xs text-amber-500 font-medium hidden sm:block">Dev:</span>
            <div className="relative">
              <select
                value={currentUser?.user_id ?? ''}
                onChange={e => {
                  const u = users.find(u => u.user_id === Number(e.target.value))
                  if (u) setCurrentUser(u)
                }}
                className="appearance-none bg-white border border-amber-200 text-gray-700 text-sm rounded-lg pl-3 pr-8 py-1.5 focus:outline-none focus:ring-2 focus:ring-amber-400 focus:border-transparent cursor-pointer shadow-sm"
              >
                {grouped.length > 0
                  ? grouped.map(group => (
                      <optgroup key={group.label} label={group.label}>
                        {group.users.map(u => (
                          <option key={u.user_id} value={u.user_id}>
                            {u.full_name} ({ROLE_LABELS[u.role] ?? u.role})
                          </option>
                        ))}
                      </optgroup>
                    ))
                  : users.map(u => (
                      <option key={u.user_id} value={u.user_id}>{u.full_name}</option>
                    ))
                }
              </select>
              <ChevronDown className="w-3.5 h-3.5 text-gray-400 absolute right-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
            </div>
            {currentUser && (
              <span className={`text-xs px-2 py-1 rounded-full font-medium ${ROLE_COLORS[currentUser.role] ?? 'bg-gray-100 text-gray-600'}`}>
                {ROLE_LABELS[currentUser.role] ?? currentUser.role}
              </span>
            )}
          </>
        )}
      </div>
    </header>
  )
}

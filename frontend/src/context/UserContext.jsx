import { createContext, useContext, useEffect, useState } from 'react'
import api, { setCurrentUserId } from '../api'
import { useAuth } from '../contexts/AuthContext'

const UserContext = createContext(null)

export const ROLE_LABELS = {
  admin:           'Admin',
  manager:         'Manager',
  lead:            'Team Lead',
  senior_engineer: 'Sr. Engineer',
  engineer:        'Engineer',
}

export const ROLE_COLORS = {
  admin:           'bg-purple-100 text-purple-700',
  manager:         'bg-purple-100 text-purple-700',
  lead:            'bg-blue-100 text-blue-700',
  senior_engineer: 'bg-green-100 text-green-700',
  engineer:        'bg-gray-100 text-gray-600',
}

// Role hierarchy levels — higher = more access
export const ROLE_LEVEL = {
  engineer:        1,
  senior_engineer: 2,
  lead:            3,
  manager:         4,
  admin:           5,
}

export function UserProvider({ children }) {
  const { user: authUser } = useAuth()
  const [users, setUsers]           = useState([])
  const [teamsMap, setTeamsMap]     = useState({}) // { team_id: team_name }
  const [departments, setDepartments] = useState([]) // full dept objects
  const [currentUser, setCurrentUserState] = useState(null)
  const [bootstrapping, setBootstrapping] = useState(true)
  const [toast, setToast]           = useState(null) // { msg, type }

  const setCurrentUser = (user) => {
    setCurrentUserState(user)
    setCurrentUserId(user?.user_id ?? null)
  }

  const showToast = (msg, type = 'error') => {
    setToast({ msg, type })
    setTimeout(() => setToast(null), 4000)
  }

  useEffect(() => {
    Promise.all([
      api.get('/users/'),
      api.get('/teams/'),
      api.get('/departments/'),
    ])
      .then(([usersRes, teamsRes, deptsRes]) => {
        const userList = usersRes.data
        const map = {}
        teamsRes.data.forEach(t => { map[t.team_id] = t.team_name })
        setUsers(userList)
        setTeamsMap(map)
        setDepartments(Array.isArray(deptsRes.data) ? deptsRes.data : [])
        // Use the authenticated user if available, else fall back to first admin
        const loggedIn = authUser
          ? userList.find(u => u.user_id === authUser.id) || null
          : null
        const preferred =
          loggedIn ||
          userList.find(u => u.role === 'admin') ||
          userList.find(u => u.role === 'manager') ||
          userList[0] ||
          null
        setCurrentUser(preferred)
      })
      .catch(() => {})
      .finally(() => setBootstrapping(false))
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  // Sync currentUser whenever authUser changes (e.g. after /auth/me resolves on mount,
  // or after login/register updates AuthContext before users list is fetched)
  useEffect(() => {
    if (!authUser || users.length === 0) return
    const matched = users.find(u => u.user_id === authUser.id)
    if (matched) setCurrentUser(matched)
  }, [authUser, users]) // eslint-disable-line react-hooks/exhaustive-deps

  const roleLevel = (role) => ROLE_LEVEL[role] ?? 0

  const isAdmin       = currentUser?.role === 'admin'
  const isManager     = currentUser?.role === 'manager'
  const isLead        = currentUser?.role === 'lead'
  // Legacy helper used in various pages
  const isAdminOrManager = isAdmin || isManager
  // Old name kept for backward compat in existing pages
  const isTeamLead    = isLead

  const canReopen          = roleLevel(currentUser?.role) >= roleLevel('lead')
  const canCreatePostmortem = roleLevel(currentUser?.role) >= roleLevel('senior_engineer')
  const canManageRoles     = isAdmin || isManager

  const currentTeamName = currentUser?.team_id ? (teamsMap[currentUser.team_id] ?? null) : null

  // Build department map for quick lookup: dept_id → dept
  const deptsMap = departments.reduce((acc, d) => { acc[d.department_id] = d; return acc }, {})

  // Department of current user (via their team)
  const currentDeptId = currentUser?.department_id ?? null
  const currentDeptName = currentDeptId ? (deptsMap[currentDeptId]?.department_name ?? null) : null

  return (
    <UserContext.Provider
      value={{
        currentUser,
        setCurrentUser,
        users,
        teamsMap,
        departments,
        deptsMap,
        isAdmin,
        isManager,
        isLead,
        isAdminOrManager,
        isTeamLead,          // backward compat alias for isLead
        canReopen,
        canCreatePostmortem,
        canManageRoles,
        currentTeamName,
        currentDeptId,
        currentDeptName,
        bootstrapping,
        toast,
        showToast,
      }}
    >
      {children}
    </UserContext.Provider>
  )
}

export function useUser() {
  return useContext(UserContext)
}

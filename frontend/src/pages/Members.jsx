import { useEffect, useState } from 'react'
import { UserCog } from 'lucide-react'
import api from '../api'
import { useUser, ROLE_LABELS, ROLE_COLORS } from '../context/UserContext'
import LoadingSpinner from '../components/LoadingSpinner'
import ErrorAlert from '../components/ErrorAlert'
import Modal from '../components/Modal'

const VALID_ROLES = ['engineer', 'senior_engineer', 'lead', 'manager', 'admin']

const inputCls   = 'w-full border border-gray-300 bg-white text-gray-900 text-sm rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-transparent placeholder-gray-400'
const selectCls  = 'w-full border border-gray-300 bg-white text-gray-700 text-sm rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-transparent'

function RoleBadge({ role }) {
  return (
    <span className={`inline-block text-xs font-medium px-2 py-0.5 rounded-full ${ROLE_COLORS[role] ?? 'bg-gray-100 text-gray-600'}`}>
      {ROLE_LABELS[role] ?? role}
    </span>
  )
}

export default function Members() {
  const { currentUser, isAdmin, isManager, isAdminOrManager, currentDeptId, showToast, departments } = useUser()

  const [members, setMembers]     = useState([])
  const [teams, setTeams]         = useState([])
  const [loading, setLoading]     = useState(true)
  const [error, setError]         = useState(null)

  const [roleTarget, setRoleTarget] = useState(null)
  const [roleForm, setRoleForm]     = useState({ new_role: '', new_team_id: '', reason: '', replacement_lead_id: '', department_id: '', previous_manager_action: '', previous_manager_team_id: '' })
  const [roleSubmitting, setRoleSubmitting] = useState(false)
  const [roleError, setRoleError]   = useState(null)

  const fetchMembers = () => {
    setLoading(true)
    const params = {}
    if (isManager && !isAdmin && currentDeptId) {
      params.department_id = currentDeptId
    }
    Promise.all([
      api.get('/users/', { params }),
      api.get('/teams/'),
    ])
      .then(([usersRes, teamsRes]) => {
        setMembers(Array.isArray(usersRes.data) ? usersRes.data : [])
        setTeams(Array.isArray(teamsRes.data) ? teamsRes.data : [])
      })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }

  useEffect(() => { fetchMembers() }, [currentUser?.user_id])

  const openRoleModal = (user) => {
    setRoleTarget(user)
    setRoleForm({ new_role: user.role, new_team_id: user.team_id ?? '', reason: '', replacement_lead_id: '', department_id: '', previous_manager_action: '', previous_manager_team_id: '' })
    setRoleError(null)
  }

  const handleRoleSubmit = e => {
    e.preventDefault()
    if (!roleForm.new_role) { setRoleError('New role is required'); return }
    const isPromotingLeadToManager = roleTarget?.role === 'lead' && roleForm.new_role === 'manager'
    if (isPromotingLeadToManager && !roleForm.replacement_lead_id) {
      setRoleError('A replacement team lead is required when promoting a lead to manager')
      return
    }
    if (roleForm.new_role === 'manager' && isAdmin && !roleForm.department_id) {
      setRoleError('Please select a department for the new manager')
      return
    }
    if (existingMgr && !roleForm.previous_manager_action) {
      setRoleError(`Please specify what should happen to the current manager (${existingMgr.full_name})`)
      return
    }
    if (existingMgr && ['demote_to_lead', 'demote_to_engineer'].includes(roleForm.previous_manager_action) && !roleForm.previous_manager_team_id) {
      setRoleError('Please select a team to assign the outgoing manager to')
      return
    }
    setRoleSubmitting(true)
    setRoleError(null)
    api.put(`/users/${roleTarget.user_id}/role`, {
      new_role: roleForm.new_role,
      new_team_id: roleForm.new_team_id ? Number(roleForm.new_team_id) : null,
      department_id: roleForm.department_id ? Number(roleForm.department_id) : null,
      reason: roleForm.reason || null,
      replacement_lead_id: roleForm.replacement_lead_id ? Number(roleForm.replacement_lead_id) : null,
      previous_manager_action: roleForm.previous_manager_action || null,
      previous_manager_team_id: roleForm.previous_manager_team_id ? Number(roleForm.previous_manager_team_id) : null,
    })
      .then(() => {
        setRoleTarget(null)
        fetchMembers()
        showToast(`Role updated to ${ROLE_LABELS[roleForm.new_role] ?? roleForm.new_role}`, 'success')
      })
      .catch(e => {
        const msg = e.response?.data?.detail || e.message
        if (e.response?.status === 403) {
          showToast(`Permission denied: ${msg}`)
          setRoleTarget(null)
        } else {
          setRoleError(msg)
        }
      })
      .finally(() => setRoleSubmitting(false))
  }

  const needsTeam = ['engineer', 'senior_engineer', 'lead'].includes(roleForm.new_role)
  const isPromotingLeadToManager = roleTarget?.role === 'lead' && roleForm.new_role === 'manager'

  // Manager replacement helpers (used in both validation and JSX)
  const selectedDept = isAdmin && roleForm.new_role === 'manager' && roleForm.department_id
    ? departments.find(d => d.department_id === Number(roleForm.department_id))
    : null
  const existingMgr = selectedDept?.manager_id && roleTarget && selectedDept.manager_id !== roleTarget.user_id
    ? members.find(m => m.user_id === selectedDept.manager_id)
    : null

  // Filter available roles based on actor permissions
  const availableRoles = isAdmin
    ? VALID_ROLES
    : VALID_ROLES.filter(r => ['engineer', 'senior_engineer', 'lead'].includes(r))

  // Candidates for replacement lead: senior_engineers and engineers from the same team
  const replacementCandidates = roleTarget
    ? members.filter(m =>
        m.team_id === roleTarget.team_id &&
        ['senior_engineer', 'engineer'].includes(m.role) &&
        m.user_id !== roleTarget.user_id
      )
    : []

  // A manager can change roles for engineer/senior_engineer/lead only (not admin or manager)
  const canChangeRoleFor = (m) => {
    if (m.user_id === currentUser?.user_id) return false
    if (isAdmin) return true
    if (isManager) return !['admin', 'manager'].includes(m.role)
    return false
  }

  if (loading) return <LoadingSpinner />
  if (error)   return <div className="p-6"><ErrorAlert message={error} /></div>

  // Group by department — everyone can view this page
  const grouped = members.reduce((acc, m) => {
    const key = m.department_name || 'No Department'
    if (!acc[key]) acc[key] = []
    acc[key].push(m)
    return acc
  }, {})

  return (
    <div className="p-6 space-y-5">
      <div>
        <h2 className="text-lg font-semibold text-gray-900">People</h2>
        <p className="text-sm text-gray-500 mt-0.5">
          {members.length} {isManager && !isAdmin ? 'department ' : ''}members
        </p>
      </div>

      {Object.entries(grouped).map(([deptName, deptMembers]) => (
        <div key={deptName}>
          <h3 className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-2">{deptName}</h3>
          <div className="bg-white rounded-lg border border-gray-200 shadow-sm overflow-hidden">
            <table className="w-full text-sm">
              <thead className="bg-gray-50 border-b border-gray-200">
                <tr>
                  <th className="text-left px-4 py-3 text-xs font-semibold text-gray-500 uppercase tracking-wider">Name</th>
                  <th className="text-left px-4 py-3 text-xs font-semibold text-gray-500 uppercase tracking-wider hidden sm:table-cell">Email</th>
                  <th className="text-left px-4 py-3 text-xs font-semibold text-gray-500 uppercase tracking-wider">Role</th>
                  <th className="text-left px-4 py-3 text-xs font-semibold text-gray-500 uppercase tracking-wider hidden md:table-cell">Team / Dept</th>
                  {isAdminOrManager && <th className="px-4 py-3" />}
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {deptMembers.map(m => (
                  <tr key={m.user_id} className={`hover:bg-gray-50 transition-colors ${!m.is_active ? 'opacity-50' : ''}`}>
                    <td className="px-4 py-3">
                      <span className="font-medium text-gray-900">{m.full_name}</span>
                      {!m.is_active && <span className="ml-2 text-xs text-gray-400">(inactive)</span>}
                    </td>
                    <td className="px-4 py-3 text-gray-500 hidden sm:table-cell">{m.email}</td>
                    <td className="px-4 py-3"><RoleBadge role={m.role} /></td>
                    <td className="px-4 py-3 hidden md:table-cell">
                      {m.role === 'manager'
                        ? m.department_name
                          ? <span className="text-xs font-medium px-2 py-0.5 rounded-full bg-indigo-100 text-indigo-700">{m.department_name}</span>
                          : <span className="text-gray-400">—</span>
                        : <span className="text-gray-500">{m.team_name ?? '—'}</span>
                      }
                    </td>
                    {isAdminOrManager && (
                      <td className="px-4 py-3 text-right">
                        {canChangeRoleFor(m) && (
                          <button
                            onClick={() => openRoleModal(m)}
                            className="text-xs px-2.5 py-1 text-gray-600 border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors flex items-center gap-1 ml-auto"
                          >
                            <UserCog className="w-3 h-3" /> Change Role
                          </button>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ))}

      {members.length === 0 && (
        <div className="py-12 text-center text-gray-400">No members found</div>
      )}

      {/* Change Role Modal */}
      {roleTarget && (
        <Modal title={`Change Role — ${roleTarget.full_name}`} onClose={() => setRoleTarget(null)}>
          <form onSubmit={handleRoleSubmit} className="space-y-4">
            <div className="bg-gray-50 rounded-lg px-3 py-2 border border-gray-200">
              <p className="text-xs text-gray-500">Current role</p>
              <div className="flex items-center gap-2 mt-1">
                <RoleBadge role={roleTarget.role} />
                {roleTarget.team_name && <span className="text-xs text-gray-600">· {roleTarget.team_name}</span>}
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1.5">New Role *</label>
              <select
                value={roleForm.new_role}
                onChange={e => setRoleForm(f => ({ ...f, new_role: e.target.value, replacement_lead_id: '' }))}
                className={selectCls}
              >
                {availableRoles.map(r => (
                  <option key={r} value={r}>{ROLE_LABELS[r] ?? r}</option>
                ))}
              </select>
            </div>

            {/* Department selector when promoting to manager (admin only) */}
            {roleForm.new_role === 'manager' && isAdmin && (
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1.5">Department *</label>
                <select
                  value={roleForm.department_id}
                  onChange={e => setRoleForm(f => ({ ...f, department_id: e.target.value, previous_manager_action: '', previous_manager_team_id: '' }))}
                  className={selectCls}
                >
                  <option value="">— select department —</option>
                  {departments.map(d => (
                    <option key={d.department_id} value={d.department_id}>{d.department_name}</option>
                  ))}
                </select>
              </div>
            )}

            {/* Existing department manager replacement */}
            {existingMgr && (
              <div className="bg-amber-50 border border-amber-200 rounded-lg p-3 space-y-2">
                <p className="text-xs font-medium text-amber-800">
                  This department already has a manager: <strong>{existingMgr.full_name}</strong>
                </p>
                <p className="text-xs text-amber-700">What should happen to them?</p>
                <div className="space-y-1.5">
                  {[
                    { value: 'demote_to_lead', label: 'Demote to Team Lead' },
                    { value: 'demote_to_engineer', label: 'Demote to Engineer' },
                    { value: 'deactivate', label: 'Deactivate (departed / graduated)' },
                  ].map(opt => (
                    <label key={opt.value} className="flex items-center gap-2 text-xs text-gray-700 cursor-pointer">
                      <input
                        type="radio"
                        name="previous_manager_action"
                        value={opt.value}
                        checked={roleForm.previous_manager_action === opt.value}
                        onChange={e => setRoleForm(f => ({ ...f, previous_manager_action: e.target.value, previous_manager_team_id: '' }))}
                      />
                      {opt.label}
                    </label>
                  ))}
                </div>
                {['demote_to_lead', 'demote_to_engineer'].includes(roleForm.previous_manager_action) && (
                  <div>
                    <label className="block text-xs font-medium text-gray-700 mb-1">Assign to team *</label>
                    <select
                      value={roleForm.previous_manager_team_id}
                      onChange={e => setRoleForm(f => ({ ...f, previous_manager_team_id: e.target.value }))}
                      className={selectCls}
                    >
                      <option value="">— select team —</option>
                      {teams.map(t => (
                        <option key={t.team_id} value={t.team_id}>{t.team_name}</option>
                      ))}
                    </select>
                  </div>
                )}
              </div>
            )}

            {needsTeam && !isPromotingLeadToManager && (
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1.5">
                  Team {roleForm.new_role === 'lead' ? '*' : ''}
                </label>
                <select
                  value={roleForm.new_team_id}
                  onChange={e => setRoleForm(f => ({ ...f, new_team_id: e.target.value }))}
                  className={selectCls}
                >
                  <option value="">— keep current team —</option>
                  {teams.map(t => (
                    <option key={t.team_id} value={t.team_id}>{t.team_name}</option>
                  ))}
                </select>
              </div>
            )}

            {isPromotingLeadToManager && (
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1.5">
                  Replacement Team Lead *
                </label>
                {replacementCandidates.length === 0 ? (
                  <p className="text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
                    No eligible candidates (senior engineers or engineers) found in this team.
                    Add members to the team before promoting this lead.
                  </p>
                ) : (
                  <select
                    value={roleForm.replacement_lead_id}
                    onChange={e => setRoleForm(f => ({ ...f, replacement_lead_id: e.target.value }))}
                    className={selectCls}
                  >
                    <option value="">— select replacement —</option>
                    {replacementCandidates.map(m => (
                      <option key={m.user_id} value={m.user_id}>
                        {m.full_name} ({ROLE_LABELS[m.role] ?? m.role})
                      </option>
                    ))}
                  </select>
                )}
              </div>
            )}

            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1.5">Reason</label>
              <input
                value={roleForm.reason}
                onChange={e => setRoleForm(f => ({ ...f, reason: e.target.value }))}
                placeholder="e.g. Promoted for excellent performance"
                className={inputCls}
              />
            </div>

            {roleError && <p className="text-xs text-red-600 bg-red-50 px-3 py-2 rounded-lg">{roleError}</p>}

            <div className="flex justify-end gap-2 pt-1 border-t border-gray-100">
              <button
                type="button"
                onClick={() => setRoleTarget(null)}
                className="px-4 py-2 text-sm text-gray-600 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={roleSubmitting}
                className="px-4 py-2 bg-green-600 hover:bg-green-700 disabled:opacity-50 text-white text-sm font-medium rounded-lg transition-colors"
              >
                {roleSubmitting ? 'Saving...' : 'Update Role'}
              </button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  )
}

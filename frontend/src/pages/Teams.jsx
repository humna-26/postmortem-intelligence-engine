import { useEffect, useState } from 'react'
import { Users, Plus, Pencil, Trash2 } from 'lucide-react'
import api from '../api'
import { useUser } from '../context/UserContext'
import LoadingSpinner from '../components/LoadingSpinner'
import ErrorAlert from '../components/ErrorAlert'
import Modal from '../components/Modal'

const EMPTY_FORM = { team_name: '', slack_channel: '' }

const inputCls = 'w-full border border-gray-300 bg-white text-gray-900 text-sm rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-transparent placeholder-gray-400'

const ROLE_BADGE = {
  admin:           'bg-purple-100 text-purple-700',
  manager:         'bg-purple-100 text-purple-700',
  lead:            'bg-blue-100 text-blue-700',
  senior_engineer: 'bg-indigo-100 text-indigo-700',
  engineer:        'bg-gray-100 text-gray-600',
}
const ROLE_LABEL = {
  admin:           'Admin',
  manager:         'Manager',
  lead:            'Lead',
  senior_engineer: 'Sr. Eng',
  engineer:        'Engineer',
}

export default function Teams() {
  const { isAdminOrManager, isAdmin, currentTeamName, departments } = useUser()

  const [dashboard, setDashboard] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const [allUsers, setAllUsers] = useState([])

  const [showModal, setShowModal] = useState(false)
  const [form, setForm] = useState(EMPTY_FORM)
  const [submitting, setSubmitting] = useState(false)
  const [formError, setFormError] = useState(null)

  const [editTarget, setEditTarget] = useState(null)
  const [editForm, setEditForm] = useState(EMPTY_FORM)
  const [editSubmitting, setEditSubmitting] = useState(false)
  const [editError, setEditError] = useState(null)

  const [confirmDelete, setConfirmDelete] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState(null)

  const fetchTeams = () => {
    setLoading(true)
    api.get('/analytics/team-dashboard')
      .then(r => setDashboard(Array.isArray(r.data) ? r.data : [r.data]))
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    fetchTeams()
    api.get('/users/').then(r => setAllUsers(Array.isArray(r.data) ? r.data : [])).catch(() => {})
  }, [])

  // Group users by team_id for quick lookup
  const membersByTeam = allUsers.reduce((acc, user) => {
    if (user.team_id != null) {
      if (!acc[user.team_id]) acc[user.team_id] = []
      acc[user.team_id].push(user)
    }
    return acc
  }, {})

  const visibleTeams = isAdminOrManager
    ? dashboard
    : dashboard.filter(t => t.team_name === currentTeamName)

  // Build department name → manager name lookup from UserContext departments
  const deptManagerMap = departments.reduce((acc, d) => {
    if (d.department_name) acc[d.department_name] = d.manager_name ?? null
    return acc
  }, {})
  const deptDescMap = departments.reduce((acc, d) => {
    if (d.department_name) acc[d.department_name] = d.description ?? null
    return acc
  }, {})

  // Group teams by department_name
  const groupedTeams = visibleTeams.reduce((acc, team) => {
    const key = team.department_name || 'Unassigned'
    if (!acc[key]) acc[key] = []
    acc[key].push(team)
    return acc
  }, {})

  const openModal = () => { setForm(EMPTY_FORM); setFormError(null); setShowModal(true) }

  const handleSubmit = e => {
    e.preventDefault()
    if (!form.team_name.trim()) { setFormError('Team name is required'); return }
    setSubmitting(true)
    setFormError(null)
    api.post('/teams/', { team_name: form.team_name.trim(), slack_channel: form.slack_channel || null })
      .then(() => { setShowModal(false); fetchTeams() })
      .catch(e => setFormError(e.response?.data?.detail || e.message))
      .finally(() => setSubmitting(false))
  }

  const closeModal = () => { setShowModal(false); setFormError(null) }

  const openEditModal = team => {
    setEditTarget(team)
    setEditForm({ team_name: team.team_name, slack_channel: '' })
    setEditError(null)
    // Fetch full team data to pre-fill slack_channel (not included in dashboard view)
    api.get(`/teams/${team.team_id}`)
      .then(r => setEditForm({ team_name: r.data.team_name, slack_channel: r.data.slack_channel || '' }))
      .catch(() => {})
  }

  const handleEditSubmit = e => {
    e.preventDefault()
    if (!editForm.team_name.trim()) { setEditError('Team name is required'); return }
    if (!editTarget?.team_id) { setEditError('Invalid team'); return }
    setEditSubmitting(true)
    setEditError(null)
    api.put(`/teams/${editTarget.team_id}`, { team_name: editForm.team_name.trim(), slack_channel: editForm.slack_channel || null })
      .then(() => { setEditTarget(null); fetchTeams() })
      .catch(e => setEditError(e.response?.data?.detail || e.message))
      .finally(() => setEditSubmitting(false))
  }

  const handleDelete = () => {
    if (!confirmDelete) return
    setDeleting(true)
    setDeleteError(null)
    api.delete(`/teams/${confirmDelete.team_id}`)
      .then(() => { setConfirmDelete(null); fetchTeams() })
      .catch(e => {
        const msg = e.response?.data?.detail || e.message || ''
        setDeleteError(
          e.response?.status === 409 || e.response?.status === 500 || /foreign|service/i.test(msg)
            ? 'Cannot delete team with existing services.'
            : msg
        )
      })
      .finally(() => setDeleting(false))
  }

  if (loading) return <LoadingSpinner />
  if (error) return <div className="p-6"><ErrorAlert message={error} /></div>

  return (
    <div className="p-6 space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-gray-900">Teams</h2>
          <p className="text-sm text-gray-500 mt-0.5">{visibleTeams.length} teams</p>
        </div>
        {isAdminOrManager && (
          <button
            onClick={openModal}
            className="flex items-center gap-1.5 px-4 py-2 bg-green-600 hover:bg-green-700 text-white text-sm font-medium rounded-lg transition-colors shadow-sm"
          >
            <Plus className="w-4 h-4" /> Add Team
          </button>
        )}
      </div>

      {visibleTeams.length === 0 && (
        <div className="py-12 text-center text-gray-400">No team data available</div>
      )}

      <div className="space-y-8">
        {Object.entries(groupedTeams).map(([deptName, deptTeams]) => (
          <div key={deptName}>
            {/* Department header */}
            <div className="flex items-baseline gap-2 mb-4 pb-2 border-b border-gray-200">
              <h3 className="text-sm font-semibold text-gray-800">{deptName}</h3>
              {deptManagerMap[deptName] && (
                <span className="text-xs text-gray-500">· Head: {deptManagerMap[deptName]}</span>
              )}
              {deptDescMap[deptName] && (
                <span className="text-xs text-gray-400 hidden lg:inline">— {deptDescMap[deptName]}</span>
              )}
            </div>

            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {deptTeams.map(team => {
                const members = membersByTeam[team.team_id] || []
                const visibleMembers = members.slice(0, 4)
                const extraCount = members.length - visibleMembers.length

                return (
                  <div key={team.team_id} className="bg-white rounded-lg border border-gray-200 shadow-sm p-5">
                    <div className="flex items-center justify-between mb-4">
                      <div className="flex items-center gap-2.5">
                        <div className="p-2 bg-blue-50 rounded-lg">
                          <Users className="w-4 h-4 text-blue-600" />
                        </div>
                        <span className="text-sm font-semibold text-gray-900">{team.team_name}</span>
                      </div>
                      <div className="flex items-center gap-1">
                        {isAdminOrManager && (
                          <button
                            onClick={() => openEditModal(team)}
                            className="p-1.5 text-gray-400 hover:text-gray-600 hover:bg-gray-100 rounded-md transition-colors"
                            title="Edit team"
                          >
                            <Pencil className="w-3.5 h-3.5" />
                          </button>
                        )}
                        {isAdminOrManager && (
                          <button
                            onClick={() => { setConfirmDelete(team); setDeleteError(null) }}
                            className="p-1.5 text-gray-400 hover:text-red-600 hover:bg-red-50 rounded-md transition-colors"
                            title="Delete team"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </div>
                    </div>

                    <div className="grid grid-cols-3 gap-3">
                      <div className="bg-gray-50 rounded-lg p-3 text-center border border-gray-100">
                        <div className="text-xl font-bold text-gray-900">{team.total_incidents ?? '—'}</div>
                        <div className="text-xs text-gray-500 mt-0.5">Total</div>
                      </div>
                      <div className="bg-orange-50 rounded-lg p-3 text-center border border-orange-100">
                        <div className="text-xl font-bold text-orange-600">{team.open_incidents ?? team.active_incidents ?? '—'}</div>
                        <div className="text-xs text-gray-500 mt-0.5">Open</div>
                      </div>
                      <div className="bg-green-50 rounded-lg p-3 text-center border border-green-100">
                        <div className="text-xl font-bold text-green-600">
                          {team.avg_mttr_minutes != null ? Math.round(team.avg_mttr_minutes) : '—'}
                        </div>
                        <div className="text-xs text-gray-500 mt-0.5">MTTR (min)</div>
                      </div>
                    </div>

                    {/* Team Members */}
                    {members.length > 0 && (
                      <div className="mt-3 pt-3 border-t border-gray-100">
                        <p className="text-xs font-medium text-gray-500 mb-2">
                          Members <span className="text-gray-400 font-normal">({members.length})</span>
                        </p>
                        <div className="space-y-1.5">
                          {visibleMembers.map(m => (
                            <div key={m.user_id} className="flex items-center justify-between gap-2">
                              <span className="text-xs text-gray-700 truncate">{m.full_name}</span>
                              <span className={`shrink-0 text-[10px] font-medium px-1.5 py-0.5 rounded-full ${ROLE_BADGE[m.role] ?? 'bg-gray-100 text-gray-600'}`}>
                                {ROLE_LABEL[m.role] ?? m.role}
                              </span>
                            </div>
                          ))}
                          {extraCount > 0 && (
                            <p className="text-[11px] text-gray-400 pt-0.5">+{extraCount} more</p>
                          )}
                        </div>
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          </div>
        ))}
      </div>

      {/* Create Modal */}
      {showModal && isAdminOrManager && (
        <Modal title="Add Team" onClose={closeModal}>
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1.5">Team Name *</label>
              <input value={form.team_name} onChange={e => setForm(f => ({ ...f, team_name: e.target.value }))} placeholder="e.g. Platform Engineering" className={inputCls} />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1.5">Slack Channel</label>
              <input value={form.slack_channel} onChange={e => setForm(f => ({ ...f, slack_channel: e.target.value }))} placeholder="#team-alerts" className={inputCls} />
            </div>
            {formError && <p className="text-xs text-red-600 bg-red-50 px-3 py-2 rounded-lg">{formError}</p>}
            <div className="flex justify-end gap-2 pt-1 border-t border-gray-100">
              <button type="button" onClick={closeModal} className="px-4 py-2 text-sm text-gray-600 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors">Cancel</button>
              <button type="submit" disabled={submitting} className="px-4 py-2 bg-green-600 hover:bg-green-700 disabled:opacity-50 text-white text-sm font-medium rounded-lg transition-colors">
                {submitting ? 'Adding...' : 'Add Team'}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {/* Edit Modal */}
      {editTarget && (
        <Modal title="Edit Team" onClose={() => setEditTarget(null)}>
          <form onSubmit={handleEditSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1.5">Team Name *</label>
              <input value={editForm.team_name} onChange={e => setEditForm(f => ({ ...f, team_name: e.target.value }))} className={inputCls} />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1.5">Slack Channel</label>
              <input value={editForm.slack_channel} onChange={e => setEditForm(f => ({ ...f, slack_channel: e.target.value }))} placeholder="#team-alerts" className={inputCls} />
            </div>
            {editError && <p className="text-xs text-red-600 bg-red-50 px-3 py-2 rounded-lg">{editError}</p>}
            <div className="flex justify-end gap-2 pt-1 border-t border-gray-100">
              <button type="button" onClick={() => setEditTarget(null)} className="px-4 py-2 text-sm text-gray-600 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors">Cancel</button>
              <button type="submit" disabled={editSubmitting} className="px-4 py-2 bg-green-600 hover:bg-green-700 disabled:opacity-50 text-white text-sm font-medium rounded-lg transition-colors">
                {editSubmitting ? 'Saving...' : 'Save Changes'}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {/* Delete Modal */}
      {confirmDelete && isAdminOrManager && (
        <Modal title="Delete Team" onClose={() => { setConfirmDelete(null); setDeleteError(null) }}>
          <div className="space-y-4">
            <p className="text-sm text-gray-700">Are you sure you want to delete <strong className="text-gray-900">{confirmDelete.team_name}</strong>? This cannot be undone.</p>
            {deleteError && <p className="text-xs text-red-600 bg-red-50 px-3 py-2 rounded-lg">{deleteError}</p>}
            <div className="flex justify-end gap-2 pt-1 border-t border-gray-100">
              <button onClick={() => { setConfirmDelete(null); setDeleteError(null) }} className="px-4 py-2 text-sm text-gray-600 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors">Cancel</button>
              <button onClick={handleDelete} disabled={deleting} className="px-4 py-2 bg-red-600 hover:bg-red-700 disabled:opacity-50 text-white text-sm font-medium rounded-lg transition-colors">
                {deleting ? 'Deleting...' : 'Delete'}
              </button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  )
}

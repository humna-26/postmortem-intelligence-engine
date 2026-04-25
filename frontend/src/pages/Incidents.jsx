import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Filter, Plus, Trash2 } from 'lucide-react'
import api from '../api'
import { useUser } from '../context/UserContext'
import SeverityBadge from '../components/SeverityBadge'
import StatusBadge from '../components/StatusBadge'
import LoadingSpinner from '../components/LoadingSpinner'
import ErrorAlert from '../components/ErrorAlert'
import Modal from '../components/Modal'

const SEVERITIES = ['', 'P1', 'P2', 'P3', 'P4']
const STATUSES = ['', 'open', 'acknowledged', 'investigating', 'resolved', 'closed']
const EMPTY_FORM = { title: '', description: '', severity: 'P3', service_id: '', assigned_to: '' }

const inputCls = 'w-full border border-gray-300 bg-white text-gray-900 text-sm rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-transparent placeholder-gray-400'
const selectCls = 'bg-white border border-gray-300 text-gray-700 text-sm rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-transparent'

export default function Incidents() {
  const { currentUser, isAdmin, users } = useUser()

  const [incidents, setIncidents] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [severity, setSeverity] = useState('')
  const [status, setStatus] = useState('')

  const [showModal, setShowModal] = useState(false)
  const [form, setForm] = useState(EMPTY_FORM)
  const [services, setServices] = useState([])
  const [submitting, setSubmitting] = useState(false)
  const [formError, setFormError] = useState(null)

  const [confirmDelete, setConfirmDelete] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState(null)

  const fetchIncidents = () => {
    setLoading(true)
    setError(null)
    const params = { limit: 100 }
    if (severity) params.severity = severity
    if (status) params.status = status
    api.get('/incidents/', { params })
      .then(r => setIncidents(r.data))
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }

  useEffect(() => { fetchIncidents() }, [severity, status])

  // Backend already scopes incidents by role (admin=all, manager=dept, lead/engineer=team)
  const visibleIncidents = incidents

  const openModal = () => {
    setForm({ ...EMPTY_FORM, assigned_to: currentUser?.user_id ?? '' })
    setFormError(null)
    setShowModal(true)
    api.get('/services/')
      .then(r => {
        setServices(r.data)
        const firstService = r.data[0]
        if (firstService) {
          const teamUsers = users.filter(u => u.team_id === firstService.team_id)
          const defaultAssignee =
            teamUsers.find(u => u.user_id === currentUser?.user_id)?.user_id ??
            teamUsers[0]?.user_id ??
            currentUser?.user_id ??
            ''
          setForm(f => ({ ...f, service_id: firstService.service_id, assigned_to: defaultAssignee }))
        }
      })
      .catch(() => {})
  }

  const handleSubmit = e => {
    e.preventDefault()
    if (!form.title.trim()) { setFormError('Title is required'); return }
    if (!form.service_id) { setFormError('Service is required'); return }
    if (!currentUser?.user_id) { setFormError('No active user selected'); return }
    setSubmitting(true)
    setFormError(null)
    api.post('/incidents/', {
      title: form.title.trim(),
      description: form.description || null,
      severity: form.severity,
      service_id: Number(form.service_id),
      reported_by: currentUser.user_id,
      assigned_to: form.assigned_to ? Number(form.assigned_to) : currentUser.user_id,
    })
      .then(() => { setShowModal(false); fetchIncidents() })
      .catch(e => setFormError(e.response?.data?.detail || e.message))
      .finally(() => setSubmitting(false))
  }

  const closeModal = () => { setShowModal(false); setFormError(null) }

  const handleDelete = () => {
    if (!confirmDelete) return
    setDeleting(true)
    setDeleteError(null)
    api.delete(`/incidents/${confirmDelete.incident_id}`)
      .then(() => { setConfirmDelete(null); fetchIncidents() })
      .catch(e => setDeleteError(e.response?.data?.detail || e.message))
      .finally(() => setDeleting(false))
  }

  return (
    <div className="p-6 space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-gray-900">Incidents</h2>
          <p className="text-sm text-gray-500 mt-0.5">{visibleIncidents.length} incidents found</p>
        </div>
        <button
          onClick={openModal}
          className="flex items-center gap-1.5 px-4 py-2 bg-green-600 hover:bg-green-700 text-white text-sm font-medium rounded-lg transition-colors shadow-sm"
        >
          <Plus className="w-4 h-4" /> Create Incident
        </button>
      </div>

      {/* Filters */}
      <div className="flex items-center gap-2 bg-white border border-gray-200 rounded-lg px-3 py-2.5 shadow-sm w-fit">
        <Filter className="w-4 h-4 text-gray-400" />
        <select
          value={severity}
          onChange={e => setSeverity(e.target.value)}
          className="bg-transparent text-gray-700 text-sm border-0 focus:outline-none focus:ring-0 cursor-pointer pr-1"
        >
          {SEVERITIES.map(s => <option key={s} value={s}>{s || 'All Severities'}</option>)}
        </select>
        <div className="w-px h-4 bg-gray-200" />
        <select
          value={status}
          onChange={e => setStatus(e.target.value)}
          className="bg-transparent text-gray-700 text-sm border-0 focus:outline-none focus:ring-0 cursor-pointer pr-1"
        >
          {STATUSES.map(s => <option key={s} value={s}>{s ? s.charAt(0).toUpperCase() + s.slice(1) : 'All Statuses'}</option>)}
        </select>
      </div>

      {loading && <LoadingSpinner />}
      {error && <ErrorAlert message={error} />}
      {!loading && !error && (
        <div className="bg-white rounded-lg border border-gray-200 shadow-sm overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="bg-gray-50 border-b border-gray-200">
                <th className="px-4 py-3 text-left text-xs text-gray-500 font-semibold uppercase tracking-wide">ID</th>
                <th className="px-4 py-3 text-left text-xs text-gray-500 font-semibold uppercase tracking-wide">Title</th>
                <th className="px-4 py-3 text-left text-xs text-gray-500 font-semibold uppercase tracking-wide">Severity</th>
                <th className="px-4 py-3 text-left text-xs text-gray-500 font-semibold uppercase tracking-wide">Status</th>
                <th className="px-4 py-3 text-left text-xs text-gray-500 font-semibold uppercase tracking-wide">Service</th>
                <th className="px-4 py-3 text-left text-xs text-gray-500 font-semibold uppercase tracking-wide">Team</th>
                <th className="px-4 py-3 text-left text-xs text-gray-500 font-semibold uppercase tracking-wide">Assigned To</th>
                <th className="px-4 py-3 text-left text-xs text-gray-500 font-semibold uppercase tracking-wide">Detected</th>
                {isAdmin && <th className="px-4 py-3 w-10" />}
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {visibleIncidents.length === 0 && (
                <tr>
                  <td colSpan={isAdmin ? 9 : 8} className="px-4 py-10 text-center text-gray-400">
                    No incidents found
                  </td>
                </tr>
              )}
              {visibleIncidents.map(inc => (
                <tr key={inc.incident_id} className="hover:bg-gray-50 transition-colors">
                  <td className="px-4 py-3 text-gray-400 text-xs font-mono">#{inc.incident_id}</td>
                  <td className="px-4 py-3 max-w-xs">
                    <Link
                      to={`/incidents/${inc.incident_id}`}
                      className="text-gray-900 hover:text-blue-600 font-medium transition-colors line-clamp-1"
                    >
                      {inc.title}
                    </Link>
                  </td>
                  <td className="px-4 py-3"><SeverityBadge severity={inc.severity} /></td>
                  <td className="px-4 py-3"><StatusBadge status={inc.status} /></td>
                  <td className="px-4 py-3 text-gray-600 text-xs">{inc.service_name}</td>
                  <td className="px-4 py-3 text-gray-500 text-xs">{inc.team_name}</td>
                  <td className="px-4 py-3 text-gray-500 text-xs">{inc.assigned_to_name || '—'}</td>
                  <td className="px-4 py-3 text-gray-400 text-xs">
                    {inc.detected_at ? new Date(inc.detected_at).toLocaleDateString() : '—'}
                  </td>
                  {isAdmin && (
                    <td className="px-4 py-3">
                      <button
                        onClick={() => { setConfirmDelete(inc); setDeleteError(null) }}
                        className="p-1.5 text-gray-400 hover:text-red-600 hover:bg-red-50 rounded-md transition-colors"
                        title="Delete incident"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Create Modal */}
      {showModal && (
        <Modal title="Create Incident" onClose={closeModal}>
          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1.5">Title *</label>
              <input
                value={form.title}
                onChange={e => setForm(f => ({ ...f, title: e.target.value }))}
                placeholder="Brief description of the incident"
                className={inputCls}
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1.5">Description</label>
              <textarea
                value={form.description}
                onChange={e => setForm(f => ({ ...f, description: e.target.value }))}
                rows={2}
                placeholder="Optional details..."
                className={`${inputCls} resize-none`}
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1.5">Severity *</label>
                <select
                  value={form.severity}
                  onChange={e => setForm(f => ({ ...f, severity: e.target.value }))}
                  className={`w-full ${selectCls}`}
                >
                  {['P1', 'P2', 'P3', 'P4'].map(s => <option key={s} value={s}>{s}</option>)}
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1.5">Service *</label>
                <select
                  value={form.service_id}
                  onChange={e => {
                    const newServiceId = Number(e.target.value)
                    const svc = services.find(s => s.service_id === newServiceId)
                    const teamUsers = users.filter(u => u.team_id === svc?.team_id)
                    const defaultAssignee =
                      teamUsers.find(u => u.user_id === currentUser?.user_id)?.user_id ??
                      teamUsers[0]?.user_id ??
                      currentUser?.user_id ??
                      ''
                    setForm(f => ({ ...f, service_id: newServiceId, assigned_to: defaultAssignee }))
                  }}
                  className={`w-full ${selectCls}`}
                >
                  {services.length === 0 && <option value="">Loading...</option>}
                  {services.map(s => <option key={s.service_id} value={s.service_id}>{s.service_name}</option>)}
                </select>
              </div>
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1.5">Assign To</label>
              <select
                value={form.assigned_to}
                onChange={e => setForm(f => ({ ...f, assigned_to: e.target.value }))}
                className={`w-full ${selectCls}`}
              >
                {(() => {
                  const svc = services.find(s => s.service_id === Number(form.service_id))
                  const teamUsers = users.filter(u => u.team_id === svc?.team_id)
                  return teamUsers.length > 0
                    ? teamUsers.map(u => <option key={u.user_id} value={u.user_id}>{u.full_name}</option>)
                    : users.map(u => <option key={u.user_id} value={u.user_id}>{u.full_name}</option>)
                })()}
              </select>
            </div>
            <div className="flex items-center gap-2 bg-gray-50 border border-gray-200 rounded-lg px-3 py-2">
              <span className="text-xs text-gray-500">Reported by:</span>
              <span className="text-xs text-gray-800 font-medium">{currentUser?.full_name ?? '—'}</span>
            </div>
            {formError && <p className="text-xs text-red-600 bg-red-50 px-3 py-2 rounded-lg">{formError}</p>}
            <div className="flex justify-end gap-2 pt-1 border-t border-gray-100">
              <button
                type="button"
                onClick={closeModal}
                className="px-4 py-2 text-sm text-gray-600 hover:text-gray-800 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                className="px-4 py-2 bg-green-600 hover:bg-green-700 disabled:opacity-50 text-white text-sm font-medium rounded-lg transition-colors"
              >
                {submitting ? 'Creating...' : 'Create Incident'}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {/* Delete Confirmation */}
      {confirmDelete && isAdmin && (
        <Modal title="Delete Incident" onClose={() => { setConfirmDelete(null); setDeleteError(null) }}>
          <div className="space-y-4">
            <p className="text-sm text-gray-700">
              Are you sure you want to delete{' '}
              <strong className="text-gray-900">#{confirmDelete.incident_id} — {confirmDelete.title}</strong>?
              This cannot be undone.
            </p>
            {deleteError && <p className="text-xs text-red-600 bg-red-50 px-3 py-2 rounded-lg">{deleteError}</p>}
            <div className="flex justify-end gap-2 pt-1 border-t border-gray-100">
              <button
                onClick={() => { setConfirmDelete(null); setDeleteError(null) }}
                className="px-4 py-2 text-sm text-gray-600 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors"
              >
                Cancel
              </button>
              <button
                onClick={handleDelete}
                disabled={deleting}
                className="px-4 py-2 bg-red-600 hover:bg-red-700 disabled:opacity-50 text-white text-sm font-medium rounded-lg transition-colors"
              >
                {deleting ? 'Deleting...' : 'Delete'}
              </button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  )
}

import { useEffect, useState } from 'react'
import { Server, Plus, Pencil, Trash2 } from 'lucide-react'
import api from '../api'
import { useUser } from '../context/UserContext'
import LoadingSpinner from '../components/LoadingSpinner'
import ErrorAlert from '../components/ErrorAlert'
import Modal from '../components/Modal'

const CRITICALITIES = ['critical', 'high', 'medium', 'low']
const STATUSES = ['active', 'degraded', 'down', 'maintenance', 'decommissioned']
const EMPTY_FORM = { service_name: '', description: '', team_id: '', criticality: 'medium', status: 'active' }

const inputCls = 'w-full border border-gray-300 bg-white text-gray-900 text-sm rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-transparent placeholder-gray-400'
const selectCls = 'w-full border border-gray-300 bg-white text-gray-700 text-sm rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-transparent'

function CriticalityBadge({ criticality }) {
  const cls = {
    critical: 'bg-red-100 text-red-700',
    high:     'bg-orange-100 text-orange-700',
    medium:   'bg-yellow-100 text-yellow-800',
    low:      'bg-blue-100 text-blue-700',
  }[criticality] || 'bg-gray-100 text-gray-600'
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium capitalize ${cls}`}>
      {criticality}
    </span>
  )
}

function ServiceStatusBadge({ status }) {
  const cls = {
    active:          'bg-green-100 text-green-700',
    degraded:        'bg-yellow-100 text-yellow-800',
    down:            'bg-red-100 text-red-700',
    maintenance:     'bg-blue-100 text-blue-700',
    decommissioned:  'bg-gray-100 text-gray-600',
  }[status] || 'bg-gray-100 text-gray-600'
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium capitalize ${cls}`}>
      {status}
    </span>
  )
}

function ServiceForm({ form, setForm, teams, error, submitting, onCancel, submitLabel }) {
  return (
    <div className="space-y-4">
      <div>
        <label className="block text-xs font-medium text-gray-700 mb-1.5">Service Name *</label>
        <input value={form.service_name} onChange={e => setForm(f => ({ ...f, service_name: e.target.value }))} placeholder="e.g. payment-service" className={inputCls} />
      </div>
      <div>
        <label className="block text-xs font-medium text-gray-700 mb-1.5">Description</label>
        <textarea value={form.description} onChange={e => setForm(f => ({ ...f, description: e.target.value }))} rows={2} placeholder="Optional description..." className={`${inputCls} resize-none`} />
      </div>
      <div>
        <label className="block text-xs font-medium text-gray-700 mb-1.5">Team *</label>
        <select value={form.team_id} onChange={e => setForm(f => ({ ...f, team_id: e.target.value }))} className={selectCls}>
          {teams.length === 0 && <option value="">Loading...</option>}
          {teams.map(t => <option key={t.team_id} value={t.team_id}>{t.team_name}</option>)}
        </select>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <div>
          <label className="block text-xs font-medium text-gray-700 mb-1.5">Criticality *</label>
          <select value={form.criticality} onChange={e => setForm(f => ({ ...f, criticality: e.target.value }))} className={selectCls}>
            {CRITICALITIES.map(c => <option key={c} value={c}>{c.charAt(0).toUpperCase() + c.slice(1)}</option>)}
          </select>
        </div>
        <div>
          <label className="block text-xs font-medium text-gray-700 mb-1.5">Status</label>
          <select value={form.status} onChange={e => setForm(f => ({ ...f, status: e.target.value }))} className={selectCls}>
            {STATUSES.map(s => <option key={s} value={s}>{s.charAt(0).toUpperCase() + s.slice(1)}</option>)}
          </select>
        </div>
      </div>
      {error && <p className="text-xs text-red-600 bg-red-50 px-3 py-2 rounded-lg">{error}</p>}
      <div className="flex justify-end gap-2 pt-1 border-t border-gray-100">
        <button type="button" onClick={onCancel} className="px-4 py-2 text-sm text-gray-600 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors">Cancel</button>
        <button type="submit" disabled={submitting} className="px-4 py-2 bg-green-600 hover:bg-green-700 disabled:opacity-50 text-white text-sm font-medium rounded-lg transition-colors">
          {submitting ? 'Saving...' : submitLabel}
        </button>
      </div>
    </div>
  )
}

export default function Services() {
  const { isAdmin, isAdminOrManager } = useUser()
  const [services, setServices] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [teams, setTeams] = useState([])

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

  const fetchServices = () => {
    api.get('/services/')
      .then(r => setServices(r.data))
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }

  const loadTeams = () => {
    api.get('/teams/').then(r => setTeams(r.data)).catch(() => {})
  }

  useEffect(() => { fetchServices() }, [])

  const openModal = () => {
    setForm(EMPTY_FORM)
    setFormError(null)
    setShowModal(true)
    api.get('/teams/')
      .then(r => {
        setTeams(r.data)
        setForm(f => ({ ...f, team_id: r.data[0]?.team_id ?? '' }))
      })
      .catch(() => {})
  }

  const handleSubmit = e => {
    e.preventDefault()
    if (!form.service_name.trim()) { setFormError('Service name is required'); return }
    if (!form.team_id) { setFormError('Team is required'); return }
    setSubmitting(true)
    setFormError(null)
    api.post('/services/', {
      service_name: form.service_name.trim(),
      description: form.description || null,
      team_id: Number(form.team_id),
      criticality: form.criticality,
      status: form.status,
    })
      .then(() => { setShowModal(false); setLoading(true); fetchServices() })
      .catch(e => setFormError(e.response?.data?.detail || e.message))
      .finally(() => setSubmitting(false))
  }

  const closeModal = () => { setShowModal(false); setFormError(null) }

  const openEditModal = svc => {
    setEditTarget(svc)
    setEditForm({ service_name: svc.service_name, description: svc.description || '', team_id: svc.team_id ?? '', criticality: svc.criticality, status: svc.status })
    setEditError(null)
    if (teams.length === 0) loadTeams()
  }

  const handleEditSubmit = e => {
    e.preventDefault()
    if (!editForm.service_name.trim()) { setEditError('Service name is required'); return }
    if (!editForm.team_id) { setEditError('Team is required'); return }
    setEditSubmitting(true)
    setEditError(null)
    api.put(`/services/${editTarget.service_id}`, {
      service_name: editForm.service_name.trim(),
      description: editForm.description || null,
      team_id: Number(editForm.team_id),
      criticality: editForm.criticality,
      status: editForm.status,
    })
      .then(() => { setEditTarget(null); fetchServices() })
      .catch(e => setEditError(e.response?.data?.detail || e.message))
      .finally(() => setEditSubmitting(false))
  }

  const handleDelete = () => {
    if (!confirmDelete) return
    setDeleting(true)
    setDeleteError(null)
    api.delete(`/services/${confirmDelete.service_id}`)
      .then(() => { setConfirmDelete(null); fetchServices() })
      .catch(e => {
        const msg = e.response?.data?.detail || e.message || ''
        setDeleteError(
          e.response?.status === 409 || e.response?.status === 500 || /foreign|incident/i.test(msg)
            ? 'Cannot delete service with existing incidents.'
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
          <h2 className="text-lg font-semibold text-gray-900">Services</h2>
          <p className="text-sm text-gray-500 mt-0.5">{services.length} services registered</p>
        </div>
        {isAdminOrManager && (
          <button
            onClick={openModal}
            className="flex items-center gap-1.5 px-4 py-2 bg-green-600 hover:bg-green-700 text-white text-sm font-medium rounded-lg transition-colors shadow-sm"
          >
            <Plus className="w-4 h-4" /> Add Service
          </button>
        )}
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {services.map(svc => (
          <div key={svc.service_id} className="bg-white rounded-lg border border-gray-200 shadow-sm p-4 hover:border-gray-300 transition-colors">
            <div className="flex items-start justify-between mb-3">
              <div className="flex items-center gap-2 min-w-0">
                <div className="p-1.5 bg-blue-50 rounded-md shrink-0">
                  <Server className="w-3.5 h-3.5 text-blue-600" />
                </div>
                <span className="text-sm font-semibold text-gray-900 truncate">{svc.service_name}</span>
              </div>
              <div className="flex items-center gap-1 shrink-0 ml-2">
                <ServiceStatusBadge status={svc.status} />
                {isAdminOrManager && (
                  <button onClick={() => openEditModal(svc)} className="p-1 text-gray-400 hover:text-gray-600 hover:bg-gray-100 rounded-md transition-colors ml-1" title="Edit service">
                    <Pencil className="w-3.5 h-3.5" />
                  </button>
                )}
                {isAdminOrManager && (
                  <button onClick={() => { setConfirmDelete(svc); setDeleteError(null) }} className="p-1 text-gray-400 hover:text-red-600 hover:bg-red-50 rounded-md transition-colors" title="Delete service">
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            </div>
            <p className="text-xs text-gray-400 mb-3 line-clamp-2 leading-relaxed">{svc.description || 'No description provided'}</p>
            <div className="flex items-center justify-between">
              <CriticalityBadge criticality={svc.criticality} />
              <span className="text-xs text-gray-400">{svc.team_name}</span>
            </div>
          </div>
        ))}
        {services.length === 0 && (
          <div className="col-span-3 py-12 text-center text-gray-400">No services found</div>
        )}
      </div>

      {/* Create Modal */}
      {showModal && (
        <Modal title="Add Service" onClose={closeModal}>
          <form onSubmit={handleSubmit}>
            <ServiceForm form={form} setForm={setForm} teams={teams} error={formError} submitting={submitting} onCancel={closeModal} submitLabel="Add Service" />
          </form>
        </Modal>
      )}

      {/* Edit Modal */}
      {editTarget && (
        <Modal title="Edit Service" onClose={() => setEditTarget(null)}>
          <form onSubmit={handleEditSubmit}>
            <ServiceForm form={editForm} setForm={setEditForm} teams={teams} error={editError} submitting={editSubmitting} onCancel={() => setEditTarget(null)} submitLabel="Save Changes" />
          </form>
        </Modal>
      )}

      {/* Delete Modal */}
      {confirmDelete && (
        <Modal title="Delete Service" onClose={() => { setConfirmDelete(null); setDeleteError(null) }}>
          <div className="space-y-4">
            <p className="text-sm text-gray-700">Are you sure you want to delete <strong className="text-gray-900">{confirmDelete.service_name}</strong>? This cannot be undone.</p>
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

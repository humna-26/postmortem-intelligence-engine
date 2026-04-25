import { useEffect, useState, useCallback } from 'react'
import { useParams, Link } from 'react-router-dom'
import {
  ArrowLeft, Clock, User, Server, Activity, GitBranch,
  CheckCircle, FileText, Plus, StickyNote, Pencil, X, RotateCcw, Zap,
} from 'lucide-react'
import api from '../api'
import { useUser } from '../context/UserContext'
import SeverityBadge from '../components/SeverityBadge'
import StatusBadge from '../components/StatusBadge'
import LoadingSpinner from '../components/LoadingSpinner'
import ErrorAlert from '../components/ErrorAlert'
import Modal from '../components/Modal'

const TRANSITIONS = {
  open:          { label: 'Acknowledge',         next: 'acknowledged' },
  acknowledged:  { label: 'Start Investigation', next: 'investigating' },
  investigating: { label: 'Resolve',             next: 'resolved' },
  resolved:      { label: 'Close',               next: 'closed' },
}

const EMPTY_PM_FORM = { summary: '', root_cause: '', impact_description: '', lessons_learned: '', author_id: '' }
const EMPTY_AI_FORM = { description: '', assignee_id: '', priority: 'medium', deadline: '' }
const EMPTY_EDIT_INC_FORM = { title: '', description: '', severity: 'P3' }
const EMPTY_EDIT_PM_FORM = { summary: '', root_cause: '', impact_description: '', lessons_learned: '' }

const inputCls = 'w-full border border-gray-300 bg-white text-gray-900 text-sm rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-transparent placeholder-gray-400'
const selectCls = 'w-full border border-gray-300 bg-white text-gray-700 text-sm rounded-lg px-3 py-2 focus:outline-none focus:ring-2 focus:ring-green-500 focus:border-transparent'

function SectionCard({ title, icon: Icon, action, children }) {
  return (
    <div className="bg-white rounded-lg border border-gray-200 shadow-sm p-5">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-sm font-semibold text-gray-900 flex items-center gap-2">
          <Icon className="w-4 h-4 text-gray-500" /> {title}
        </h3>
        {action}
      </div>
      {children}
    </div>
  )
}

function InlineInput({ value, onChange, onSubmit, submitting, placeholder, multiline, buttonLabel = 'Add' }) {
  return (
    <div className="flex gap-2 mt-3">
      {multiline ? (
        <textarea
          value={value}
          onChange={onChange}
          placeholder={placeholder}
          rows={2}
          className={`flex-1 ${inputCls} resize-none`}
        />
      ) : (
        <input
          value={value}
          onChange={onChange}
          placeholder={placeholder}
          onKeyDown={e => e.key === 'Enter' && onSubmit()}
          className={`flex-1 ${inputCls}`}
        />
      )}
      <button
        onClick={onSubmit}
        disabled={submitting || !value.trim()}
        className="px-3 py-2 bg-green-600 hover:bg-green-700 disabled:opacity-40 text-white text-sm font-medium rounded-lg transition-colors shrink-0"
      >
        {submitting ? '...' : buttonLabel}
      </button>
    </div>
  )
}

export default function IncidentDetail() {
  const { id } = useParams()
  const { currentUser, users, isAdmin, isAdminOrManager, isTeamLead, canReopen, canCreatePostmortem, showToast } = useUser()

  const [incident, setIncident] = useState(null)
  const [timeline, setTimeline] = useState([])
  const [similar, setSimilar] = useState([])
  const [postmortem, setPostmortem] = useState(undefined)
  const [actionItems, setActionItems] = useState([])
  const [notes, setNotes] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  // Users for dropdowns come from UserContext

  const [transitioning, setTransitioning] = useState(false)
  const [transitionError, setTransitionError] = useState(null)

  const [comment, setComment] = useState('')
  const [commentSubmitting, setCommentSubmitting] = useState(false)

  const [showPmForm, setShowPmForm] = useState(false)
  const [pmForm, setPmForm] = useState(EMPTY_PM_FORM)
  const [pmSubmitting, setPmSubmitting] = useState(false)
  const [pmError, setPmError] = useState(null)

  const [showAiModal, setShowAiModal] = useState(false)
  const [aiForm, setAiForm] = useState(EMPTY_AI_FORM)
  const [aiSubmitting, setAiSubmitting] = useState(false)
  const [aiError, setAiError] = useState(null)

  const [noteContent, setNoteContent] = useState('')
  const [noteSubmitting, setNoteSubmitting] = useState(false)

  const [showEditIncModal, setShowEditIncModal] = useState(false)
  const [editIncForm, setEditIncForm] = useState(EMPTY_EDIT_INC_FORM)
  const [editIncSubmitting, setEditIncSubmitting] = useState(false)
  const [editIncError, setEditIncError] = useState(null)

  const [confirmDeleteAi, setConfirmDeleteAi] = useState(null)
  const [deletingAi, setDeletingAi] = useState(false)
  const [deleteAiError, setDeleteAiError] = useState(null)

  const [blastRadius, setBlastRadius] = useState([])

  const [showEditPmModal, setShowEditPmModal] = useState(false)
  const [editPmForm, setEditPmForm] = useState(EMPTY_EDIT_PM_FORM)
  const [editPmSubmitting, setEditPmSubmitting] = useState(false)
  const [editPmError, setEditPmError] = useState(null)

  const [successMsg, setSuccessMsg] = useState(null)

  const flash = msg => {
    setSuccessMsg(msg)
    setTimeout(() => setSuccessMsg(null), 3000)
  }

  const fetchActionItems = useCallback(pmId => {
    if (!pmId) return
    api.get('/action-items/', { params: { postmortem_id: pmId } })
      .then(r => setActionItems(r.data))
      .catch(() => {})
  }, [])

  const loadData = useCallback(() => {
    setLoading(true)
    setError(null)
    Promise.all([
      api.get(`/incidents/${id}`),
      api.get(`/incidents/${id}/timeline`),
      api.get(`/incidents/${id}/similar`).catch(() => ({ data: { similar: [] } })),
      api.get('/postmortems/').catch(() => ({ data: [] })),
      api.get(`/mongo/notes/incidents/${id}`).catch(() => ({ data: [] })),
      api.get(`/incidents/${id}/blast-radius`).catch(() => ({ data: [] })),
    ])
      .then(([inc, tl, sim, pms, notesRes, brRes]) => {
        setIncident(inc.data)
        setTimeline(tl.data)
        setSimilar(sim.data.similar || [])
        const found = (pms.data || []).find(p => p.incident_id === Number(id))
        setPostmortem(found || null)
        if (found) fetchActionItems(found.postmortem_id)
        setNotes(Array.isArray(notesRes.data) ? notesRes.data : [])
        setBlastRadius(Array.isArray(brRes.data) ? brRes.data : [])
      })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [id, fetchActionItems])

  useEffect(() => { loadData() }, [loadData])

  useEffect(() => {
    if (currentUser) {
      setPmForm(f => ({ ...f, author_id: currentUser.user_id }))
      setAiForm(f => ({ ...f, assignee_id: currentUser.user_id }))
    }
  }, [currentUser])

  const handleTransition = () => {
    const t = TRANSITIONS[incident.status]
    if (!t) return
    setTransitioning(true)
    setTransitionError(null)
    api.post(`/incidents/${id}/transition`, { new_status: t.next })
      .then(() => { loadData(); flash(`Status updated to ${t.next}`) })
      .catch(e => setTransitionError(e.response?.data?.detail || e.message))
      .finally(() => setTransitioning(false))
  }

  const handleComment = () => {
    if (!comment.trim()) return
    setCommentSubmitting(true)
    api.post(`/incidents/${id}/timeline`, { event_type: 'comment', description: comment.trim() })
      .then(() => {
        setComment('')
        api.get(`/incidents/${id}/timeline`).then(r => setTimeline(r.data))
        flash('Comment added')
      })
      .catch(() => {})
      .finally(() => setCommentSubmitting(false))
  }

  const handleCreatePostmortem = e => {
    e.preventDefault()
    if (!pmForm.summary.trim()) { setPmError('Summary is required'); return }
    if (!pmForm.root_cause.trim()) { setPmError('Root cause is required'); return }
    if (!pmForm.author_id) { setPmError('Author is required'); return }
    setPmSubmitting(true)
    setPmError(null)
    api.post('/postmortems/', {
      incident_id: Number(id),
      summary: pmForm.summary.trim(),
      root_cause: pmForm.root_cause.trim(),
      impact_description: pmForm.impact_description || null,
      lessons_learned: pmForm.lessons_learned || null,
      author_id: Number(pmForm.author_id),
    })
      .then(() => { setShowPmForm(false); loadData(); flash('Postmortem created') })
      .catch(e => setPmError(e.response?.data?.detail || e.message))
      .finally(() => setPmSubmitting(false))
  }

  const handleAddActionItem = e => {
    e.preventDefault()
    if (!aiForm.description.trim()) { setAiError('Description is required'); return }
    if (!aiForm.assignee_id) { setAiError('Assignee is required'); return }
    if (!aiForm.deadline) { setAiError('Deadline is required'); return }
    if (!postmortem) return
    setAiSubmitting(true)
    setAiError(null)
    api.post('/action-items/', {
      postmortem_id: postmortem.postmortem_id,
      description: aiForm.description.trim(),
      assignee_id: Number(aiForm.assignee_id),
      priority: aiForm.priority,
      deadline: aiForm.deadline,
    })
      .then(() => {
        setShowAiModal(false)
        setAiForm(f => ({ ...EMPTY_AI_FORM, assignee_id: f.assignee_id }))
        fetchActionItems(postmortem.postmortem_id)
        flash('Action item added')
      })
      .catch(e => setAiError(e.response?.data?.detail || e.message))
      .finally(() => setAiSubmitting(false))
  }

  const handleEditIncident = e => {
    e.preventDefault()
    if (!editIncForm.title.trim()) { setEditIncError('Title is required'); return }
    setEditIncSubmitting(true)
    setEditIncError(null)
    api.put(`/incidents/${id}`, {
      title: editIncForm.title.trim(),
      description: editIncForm.description || null,
      severity: editIncForm.severity,
    })
      .then(() => { setShowEditIncModal(false); loadData(); flash('Incident updated') })
      .catch(e => setEditIncError(e.response?.data?.detail || e.message))
      .finally(() => setEditIncSubmitting(false))
  }

  const handleDeleteActionItem = () => {
    if (!confirmDeleteAi) return
    setDeletingAi(true)
    setDeleteAiError(null)
    api.delete(`/action-items/${confirmDeleteAi}`)
      .then(() => {
        setConfirmDeleteAi(null)
        fetchActionItems(postmortem.postmortem_id)
        flash('Action item deleted')
      })
      .catch(e => setDeleteAiError(e.response?.data?.detail || e.message))
      .finally(() => setDeletingAi(false))
  }

  const handleMarkComplete = actionId => {
    api.put(`/action-items/${actionId}`, { status: 'completed' })
      .then(() => { fetchActionItems(postmortem.postmortem_id); flash('Marked as complete') })
      .catch(() => {})
  }

  const handleAddNote = () => {
    if (!noteContent.trim()) return
    setNoteSubmitting(true)
    api.post(`/mongo/notes/incidents/${id}`, {
      content: noteContent.trim(),
      author: currentUser?.full_name || 'Anonymous',
      tags: [],
    })
      .then(r => {
        setNoteContent('')
        setNotes(prev => [r.data, ...prev])
        flash('Note added')
      })
      .catch(() => {})
      .finally(() => setNoteSubmitting(false))
  }

  const handleEditPostmortem = e => {
    e.preventDefault()
    if (!editPmForm.summary.trim()) { setEditPmError('Summary is required'); return }
    if (!editPmForm.root_cause.trim()) { setEditPmError('Root cause is required'); return }
    setEditPmSubmitting(true)
    setEditPmError(null)
    api.put(`/postmortems/${postmortem.postmortem_id}`, {
      summary: editPmForm.summary.trim(),
      root_cause: editPmForm.root_cause.trim(),
      impact_description: editPmForm.impact_description || null,
      lessons_learned: editPmForm.lessons_learned || null,
    })
      .then(() => { setShowEditPmModal(false); loadData(); flash('Postmortem updated') })
      .catch(e => setEditPmError(e.response?.data?.detail || e.message))
      .finally(() => setEditPmSubmitting(false))
  }

  if (loading) return <LoadingSpinner />
  if (error) return <div className="p-6"><ErrorAlert message={error} /></div>
  if (!incident) return null

  const transition = TRANSITIONS[incident.status]
  const showCreatePostmortem = ['resolved', 'closed'].includes(incident.status) && postmortem === null

  const priorityBadge = {
    critical: 'bg-red-100 text-red-700',
    high:     'bg-orange-100 text-orange-700',
    medium:   'bg-yellow-100 text-yellow-800',
    low:      'bg-blue-100 text-blue-700',
  }

  const criticalityBadge = {
    critical: 'bg-red-100 text-red-700',
    high:     'bg-orange-100 text-orange-700',
    medium:   'bg-yellow-100 text-yellow-800',
    low:      'bg-blue-100 text-blue-700',
  }

  return (
    <div className="p-6 space-y-5 max-w-4xl">
      {/* Header */}
      <div className="flex items-center gap-3">
        <Link to="/incidents" className="p-1.5 text-gray-400 hover:text-gray-600 hover:bg-gray-100 rounded-lg transition-colors">
          <ArrowLeft className="w-5 h-5" />
        </Link>
        <div className="flex-1 min-w-0">
          <h2 className="text-lg font-semibold text-gray-900 truncate">{incident.title}</h2>
        </div>
        <span className="text-gray-400 text-sm font-mono shrink-0">#{incident.incident_id}</span>
        <button
          onClick={() => {
            setEditIncForm({ title: incident.title, description: incident.description || '', severity: incident.severity })
            setEditIncError(null)
            setShowEditIncModal(true)
          }}
          className="p-1.5 text-gray-400 hover:text-gray-600 hover:bg-gray-100 rounded-lg transition-colors"
          title="Edit incident"
        >
          <Pencil className="w-4 h-4" />
        </button>
      </div>

      {/* Status bar */}
      <div className="bg-white rounded-lg border border-gray-200 shadow-sm px-4 py-3 flex flex-wrap items-center gap-3">
        <SeverityBadge severity={incident.severity} />
        <StatusBadge status={incident.status} />
        <div className="w-px h-5 bg-gray-200" />
        {transition && (
          <button
            onClick={handleTransition}
            disabled={transitioning}
            className="flex items-center gap-1.5 px-3 py-1.5 bg-green-600 hover:bg-green-700 disabled:opacity-50 text-white text-xs font-medium rounded-lg transition-colors"
          >
            <CheckCircle className="w-3.5 h-3.5" />
            {transitioning ? 'Updating...' : transition.label}
          </button>
        )}
        {incident.status === 'closed' && canReopen && (
          <button
            onClick={() => {
              setTransitioning(true)
              setTransitionError(null)
              api.post(`/incidents/${id}/transition`, { new_status: 'open' })
                .then(() => { loadData(); flash('Incident reopened') })
                .catch(e => {
                  const msg = e.response?.data?.detail || e.message
                  if (e.response?.status === 403) {
                    showToast(`Permission denied: ${msg}`)
                  } else {
                    setTransitionError(msg)
                  }
                })
                .finally(() => setTransitioning(false))
            }}
            disabled={transitioning}
            className="flex items-center gap-1.5 px-3 py-1.5 bg-amber-500 hover:bg-amber-600 disabled:opacity-50 text-white text-xs font-medium rounded-lg transition-colors"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            {transitioning ? 'Updating...' : 'Reopen'}
          </button>
        )}
        {successMsg && (
          <span className="text-xs text-green-700 bg-green-50 border border-green-200 px-2.5 py-1 rounded-full font-medium">
            {successMsg}
          </span>
        )}
      </div>

      {transitionError && <ErrorAlert message={transitionError} />}

      {incident.description && (
        <p className="text-gray-600 text-sm leading-relaxed bg-white border border-gray-200 rounded-lg px-4 py-3 shadow-sm">
          {incident.description}
        </p>
      )}

      {/* Metadata grid */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[
          { icon: Server, label: 'Service',     value: incident.service_name },
          { icon: User,   label: 'Reported By', value: incident.reported_by_name },
          { icon: User,   label: 'Assigned To', value: incident.assigned_to_name || '—' },
          { icon: Clock,  label: 'Detected',    value: incident.detected_at ? new Date(incident.detected_at).toLocaleString() : '—' },
        ].map(({ icon: Icon, label, value }) => (
          <div key={label} className="bg-white rounded-lg p-3 border border-gray-200 shadow-sm">
            <div className="flex items-center gap-1.5 mb-1.5">
              <Icon className="w-3.5 h-3.5 text-gray-400" />
              <span className="text-xs text-gray-500 font-medium">{label}</span>
            </div>
            <span className="text-sm text-gray-900 font-medium">{value}</span>
          </div>
        ))}
      </div>

      {/* Timeline */}
      <SectionCard title="Timeline" icon={Activity}>
        {timeline.length === 0 ? (
          <p className="text-gray-400 text-sm">No timeline entries yet.</p>
        ) : (
          <div className="space-y-3">
            {timeline.map((entry, i) => (
              <div key={entry.entry_id ?? entry.id ?? i} className="flex gap-3">
                <div className="w-2 h-2 rounded-full bg-blue-400 mt-1.5 shrink-0" />
                <div>
                  <p className="text-sm text-gray-800">{entry.note ?? entry.description}</p>
                  <p className="text-xs text-gray-400 mt-0.5">
                    {(entry.occurred_at ?? entry.created_at) ? new Date(entry.occurred_at ?? entry.created_at).toLocaleString() : ''}
                    {(entry.created_by_name ?? entry.actor_name) ? ` · ${entry.created_by_name ?? entry.actor_name}` : ''}
                  </p>
                </div>
              </div>
            ))}
          </div>
        )}
        <InlineInput
          value={comment}
          onChange={e => setComment(e.target.value)}
          onSubmit={handleComment}
          submitting={commentSubmitting}
          placeholder="Add a comment..."
          buttonLabel="Comment"
        />
      </SectionCard>

      {/* Postmortem */}
      <SectionCard
        title="Postmortem"
        icon={FileText}
        action={postmortem && showCreatePostmortem ? (
          <button
            onClick={() => {
              setEditPmForm({
                summary: postmortem.summary || '',
                root_cause: postmortem.root_cause || '',
                impact_description: postmortem.impact_description || '',
                lessons_learned: postmortem.lessons_learned || '',
              })
              setEditPmError(null)
              setShowEditPmModal(true)
            }}
            className="p-1.5 text-gray-400 hover:text-gray-600 hover:bg-gray-100 rounded-lg transition-colors"
            title="Edit postmortem"
          >
            <Pencil className="w-3.5 h-3.5" />
          </button>
        ) : null}
      >
        {postmortem === undefined && (
          <p className="text-gray-400 text-sm">Loading...</p>
        )}

        {showCreatePostmortem && !showPmForm && (
          <div>
            <p className="text-gray-500 text-sm mb-3">No postmortem exists for this incident.</p>
            <button
              onClick={() => setShowPmForm(true)}
              className="flex items-center gap-1.5 px-3 py-2 bg-green-600 hover:bg-green-700 text-white text-sm font-medium rounded-lg transition-colors"
            >
              <Plus className="w-4 h-4" /> Create Postmortem
            </button>
          </div>
        )}

        {showCreatePostmortem && showPmForm && (
          <form onSubmit={handleCreatePostmortem} className="space-y-3">
            {[
              { field: 'summary',            label: 'Summary *',           placeholder: 'What happened?' },
              { field: 'root_cause',         label: 'Root Cause *',        placeholder: 'What was the underlying cause?' },
              { field: 'impact_description', label: 'Impact Description',  placeholder: 'Who was affected and how?' },
              { field: 'lessons_learned',    label: 'Lessons Learned',     placeholder: 'What can we improve?' },
            ].map(({ field, label, placeholder }) => (
              <div key={field}>
                <label className="block text-xs font-medium text-gray-700 mb-1.5">{label}</label>
                <textarea
                  value={pmForm[field]}
                  onChange={e => setPmForm(f => ({ ...f, [field]: e.target.value }))}
                  rows={2}
                  placeholder={placeholder}
                  className={`${inputCls} resize-none`}
                />
              </div>
            ))}
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1.5">Author</label>
              <div className="flex items-center gap-2 bg-gray-50 border border-gray-200 rounded-lg px-3 py-2">
                <span className="text-sm text-gray-800 font-medium">{currentUser?.full_name ?? '—'}</span>
              </div>
            </div>
            {pmError && <p className="text-xs text-red-600 bg-red-50 px-3 py-2 rounded-lg">{pmError}</p>}
            <div className="flex gap-2 pt-1">
              <button type="button" onClick={() => { setShowPmForm(false); setPmError(null) }} className="px-4 py-2 text-sm text-gray-600 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors">
                Cancel
              </button>
              <button type="submit" disabled={pmSubmitting} className="px-4 py-2 bg-green-600 hover:bg-green-700 disabled:opacity-50 text-white text-sm font-medium rounded-lg transition-colors">
                {pmSubmitting ? 'Saving...' : 'Save Postmortem'}
              </button>
            </div>
          </form>
        )}

        {postmortem && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-4">
              {[
                { label: 'Summary',         value: postmortem.summary },
                { label: 'Root Cause',      value: postmortem.root_cause },
                postmortem.impact_description && { label: 'Impact',          value: postmortem.impact_description },
                postmortem.lessons_learned  && { label: 'Lessons Learned', value: postmortem.lessons_learned },
              ].filter(Boolean).map(({ label, value }) => (
                <div key={label} className="bg-gray-50 rounded-lg px-4 py-3 border border-gray-100">
                  <span className="text-xs text-gray-500 font-semibold uppercase tracking-wider">{label}</span>
                  <p className="text-sm text-gray-800 mt-1 leading-relaxed">{value}</p>
                </div>
              ))}
            </div>
            <div className="flex items-center justify-between pt-1 border-t border-gray-100">
              <span className="text-xs text-gray-500">By {postmortem.author_name}</span>
              <span className={`text-xs px-2 py-0.5 rounded-full font-medium capitalize ${
                postmortem.status === 'published' ? 'bg-green-100 text-green-700' :
                postmortem.status === 'in_review' ? 'bg-yellow-100 text-yellow-800' :
                'bg-gray-100 text-gray-600'
              }`}>{postmortem.status}</span>
            </div>
          </div>
        )}

        {postmortem === null && !['resolved', 'closed'].includes(incident.status) && (
          <p className="text-gray-400 text-sm">Resolve the incident first to create a postmortem.</p>
        )}
      </SectionCard>

      {/* Action Items */}
      {postmortem && (
        <SectionCard title="Action Items" icon={CheckCircle}>
          <div className="space-y-2 mb-3">
            {actionItems.length === 0 && (
              <p className="text-gray-400 text-sm">No action items yet.</p>
            )}
            {actionItems.map(item => (
              <div
                key={item.action_id}
                className="flex items-start justify-between gap-3 bg-gray-50 border border-gray-100 rounded-lg p-3"
              >
                <div className="flex-1 min-w-0">
                  <p className={`text-sm ${item.status === 'completed' ? 'line-through text-gray-400' : 'text-gray-800'}`}>
                    {item.description}
                  </p>
                  <div className="flex items-center gap-2 mt-1.5">
                    <span className={`text-xs px-2 py-0.5 rounded-full font-medium capitalize ${priorityBadge[item.priority] || 'bg-gray-100 text-gray-600'}`}>
                      {item.priority}
                    </span>
                    <span className="text-xs text-gray-500">{item.assignee_name}</span>
                    {item.deadline && (
                      <span className="text-xs text-gray-400">· Due {new Date(item.deadline).toLocaleDateString()}</span>
                    )}
                  </div>
                </div>
                <div className="flex items-center gap-1 shrink-0">
                  {item.status !== 'completed' && (isAdmin || item.assignee_id === currentUser?.user_id) && (
                    <button
                      onClick={() => handleMarkComplete(item.action_id)}
                      className="px-2.5 py-1 text-xs bg-green-600 hover:bg-green-700 text-white font-medium rounded-lg transition-colors"
                    >
                      Done
                    </button>
                  )}
                  {isAdmin && (
                    <button
                      onClick={() => { setConfirmDeleteAi(item.action_id); setDeleteAiError(null) }}
                      className="p-1 text-gray-400 hover:text-red-600 hover:bg-red-50 rounded-md transition-colors"
                      title="Delete action item"
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
          <button
            onClick={() => { setAiForm(f => ({ ...EMPTY_AI_FORM, assignee_id: f.assignee_id })); setAiError(null); setShowAiModal(true) }}
            className="flex items-center gap-1.5 px-3 py-2 bg-white border border-gray-300 text-gray-700 text-sm font-medium rounded-lg hover:bg-gray-50 transition-colors"
          >
            <Plus className="w-4 h-4" /> Add Action Item
          </button>
        </SectionCard>
      )}

      {/* Investigation Notes */}
      <SectionCard title="Investigation Notes" icon={StickyNote}>
        <div className="space-y-2 mb-3">
          {notes.length === 0 && (
            <p className="text-gray-400 text-sm">No investigation notes yet.</p>
          )}
          {notes.map((note, i) => (
            <div key={note.id ?? i} className="bg-gray-50 border border-gray-100 rounded-lg p-3">
              <p className="text-sm text-gray-800 whitespace-pre-wrap leading-relaxed">{note.content}</p>
              <p className="text-xs text-gray-400 mt-1.5">
                {note.author}
                {note.created_at && ` · ${new Date(note.created_at).toLocaleString()}`}
                {note.tags?.length > 0 && ` · ${note.tags.join(', ')}`}
              </p>
            </div>
          ))}
        </div>
        <div className="space-y-2">
          {currentUser && (
            <div className="flex items-center gap-2">
              <span className="text-xs text-gray-400">Posting as:</span>
              <span className="text-xs text-gray-700 font-medium">{currentUser.full_name}</span>
            </div>
          )}
          <InlineInput
            value={noteContent}
            onChange={e => setNoteContent(e.target.value)}
            onSubmit={handleAddNote}
            submitting={noteSubmitting}
            placeholder="Add an investigation note..."
            multiline
            buttonLabel="Add Note"
          />
        </div>
      </SectionCard>

      {/* Blast Radius */}
      <SectionCard title="Impact Blast Radius" icon={Zap}>
        {blastRadius.length === 0 ? (
          <p className="text-gray-400 text-sm">No downstream services affected.</p>
        ) : (
          <div className="flex flex-wrap gap-2">
            {blastRadius.map(svc => (
              <div
                key={svc.service_id}
                className="flex items-center gap-2 bg-gray-50 border border-gray-100 rounded-lg px-3 py-2"
              >
                <span className="text-sm text-gray-800 font-medium">{svc.service_name}</span>
                <span className={`text-xs px-1.5 py-0.5 rounded font-medium capitalize ${criticalityBadge[svc.criticality] || 'bg-gray-100 text-gray-600'}`}>
                  {svc.criticality}
                </span>
                {svc.team_name && (
                  <span className="text-xs text-gray-400">{svc.team_name}</span>
                )}
              </div>
            ))}
          </div>
        )}
      </SectionCard>

      {/* Similar Incidents */}
      {similar.length > 0 && (
        <div>
          <h3 className="text-sm font-semibold text-gray-900 mb-3 flex items-center gap-2">
            <GitBranch className="w-4 h-4 text-gray-500" /> Similar Incidents
          </h3>
          <div className="space-y-2">
            {similar.map(s => (
              <Link
                key={s.incident_id}
                to={`/incidents/${s.incident_id}`}
                className="flex items-center gap-3 bg-white rounded-lg p-3 border border-gray-200 hover:border-blue-300 hover:shadow-sm transition-all"
              >
                <span className="text-xs text-gray-400 font-mono">#{s.incident_id}</span>
                <span className="text-sm text-gray-800 flex-1">{s.title}</span>
                <SeverityBadge severity={s.severity} />
              </Link>
            ))}
          </div>
        </div>
      )}

      {/* Edit Incident Modal */}
      {showEditIncModal && (
        <Modal title="Edit Incident" onClose={() => { setShowEditIncModal(false); setEditIncError(null) }}>
          <form onSubmit={handleEditIncident} className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1.5">Title *</label>
              <input value={editIncForm.title} onChange={e => setEditIncForm(f => ({ ...f, title: e.target.value }))} className={inputCls} />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1.5">Description</label>
              <textarea value={editIncForm.description} onChange={e => setEditIncForm(f => ({ ...f, description: e.target.value }))} rows={3} className={`${inputCls} resize-none`} />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1.5">Severity *</label>
              <select value={editIncForm.severity} onChange={e => setEditIncForm(f => ({ ...f, severity: e.target.value }))} className={selectCls}>
                {['P1', 'P2', 'P3', 'P4'].map(s => <option key={s} value={s}>{s}</option>)}
              </select>
            </div>
            {editIncError && <p className="text-xs text-red-600 bg-red-50 px-3 py-2 rounded-lg">{editIncError}</p>}
            <div className="flex justify-end gap-2 pt-1 border-t border-gray-100">
              <button type="button" onClick={() => { setShowEditIncModal(false); setEditIncError(null) }} className="px-4 py-2 text-sm text-gray-600 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors">Cancel</button>
              <button type="submit" disabled={editIncSubmitting} className="px-4 py-2 bg-green-600 hover:bg-green-700 disabled:opacity-50 text-white text-sm font-medium rounded-lg transition-colors">
                {editIncSubmitting ? 'Saving...' : 'Save Changes'}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {/* Delete Action Item Modal */}
      {confirmDeleteAi && (
        <Modal title="Delete Action Item" onClose={() => { setConfirmDeleteAi(null); setDeleteAiError(null) }}>
          <div className="space-y-4">
            <p className="text-sm text-gray-700">Are you sure you want to delete this action item? This cannot be undone.</p>
            {deleteAiError && <p className="text-xs text-red-600 bg-red-50 px-3 py-2 rounded-lg">{deleteAiError}</p>}
            <div className="flex justify-end gap-2 pt-1 border-t border-gray-100">
              <button onClick={() => { setConfirmDeleteAi(null); setDeleteAiError(null) }} className="px-4 py-2 text-sm text-gray-600 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors">Cancel</button>
              <button onClick={handleDeleteActionItem} disabled={deletingAi} className="px-4 py-2 bg-red-600 hover:bg-red-700 disabled:opacity-50 text-white text-sm font-medium rounded-lg transition-colors">
                {deletingAi ? 'Deleting...' : 'Delete'}
              </button>
            </div>
          </div>
        </Modal>
      )}

      {/* Edit Postmortem Modal */}
      {showEditPmModal && (
        <Modal title="Edit Postmortem" onClose={() => { setShowEditPmModal(false); setEditPmError(null) }}>
          <form onSubmit={handleEditPostmortem} className="space-y-4">
            {[
              { field: 'summary',            label: 'Summary *',           placeholder: 'What happened?' },
              { field: 'root_cause',         label: 'Root Cause *',        placeholder: 'What was the underlying cause?' },
              { field: 'impact_description', label: 'Impact Description',  placeholder: 'Who was affected and how?' },
              { field: 'lessons_learned',    label: 'Lessons Learned',     placeholder: 'What can we improve?' },
            ].map(({ field, label, placeholder }) => (
              <div key={field}>
                <label className="block text-xs font-medium text-gray-700 mb-1.5">{label}</label>
                <textarea
                  value={editPmForm[field]}
                  onChange={e => setEditPmForm(f => ({ ...f, [field]: e.target.value }))}
                  rows={2}
                  placeholder={placeholder}
                  className={`${inputCls} resize-none`}
                />
              </div>
            ))}
            {editPmError && <p className="text-xs text-red-600 bg-red-50 px-3 py-2 rounded-lg">{editPmError}</p>}
            <div className="flex justify-end gap-2 pt-1 border-t border-gray-100">
              <button type="button" onClick={() => { setShowEditPmModal(false); setEditPmError(null) }} className="px-4 py-2 text-sm text-gray-600 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors">Cancel</button>
              <button type="submit" disabled={editPmSubmitting} className="px-4 py-2 bg-green-600 hover:bg-green-700 disabled:opacity-50 text-white text-sm font-medium rounded-lg transition-colors">
                {editPmSubmitting ? 'Saving...' : 'Save Changes'}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {/* Add Action Item Modal */}
      {showAiModal && (
        <Modal title="Add Action Item" onClose={() => { setShowAiModal(false); setAiError(null) }}>
          <form onSubmit={handleAddActionItem} className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1.5">Description *</label>
              <textarea value={aiForm.description} onChange={e => setAiForm(f => ({ ...f, description: e.target.value }))} rows={2} placeholder="What needs to be done?" className={`${inputCls} resize-none`} />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1.5">Assignee *</label>
              <select value={aiForm.assignee_id} onChange={e => setAiForm(f => ({ ...f, assignee_id: e.target.value }))} className={selectCls}>
                {users.length === 0 && <option value="">Loading...</option>}
                {(isAdminOrManager
                  ? users
                  : isTeamLead
                    ? users.filter(u => u.team_id === currentUser?.team_id)
                    : users.filter(u => u.user_id === currentUser?.user_id)
                ).map(u => <option key={u.user_id} value={u.user_id}>{u.full_name}</option>)}
              </select>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1.5">Priority</label>
                <select value={aiForm.priority} onChange={e => setAiForm(f => ({ ...f, priority: e.target.value }))} className={selectCls}>
                  {['critical', 'high', 'medium', 'low'].map(p => <option key={p} value={p}>{p.charAt(0).toUpperCase() + p.slice(1)}</option>)}
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1.5">Deadline *</label>
                <input type="date" value={aiForm.deadline} onChange={e => setAiForm(f => ({ ...f, deadline: e.target.value }))} className={selectCls} />
              </div>
            </div>
            {aiError && <p className="text-xs text-red-600 bg-red-50 px-3 py-2 rounded-lg">{aiError}</p>}
            <div className="flex justify-end gap-2 pt-1 border-t border-gray-100">
              <button type="button" onClick={() => { setShowAiModal(false); setAiError(null) }} className="px-4 py-2 text-sm text-gray-600 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors">Cancel</button>
              <button type="submit" disabled={aiSubmitting} className="px-4 py-2 bg-green-600 hover:bg-green-700 disabled:opacity-50 text-white text-sm font-medium rounded-lg transition-colors">
                {aiSubmitting ? 'Adding...' : 'Add Item'}
              </button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  )
}

import { useEffect, useState } from 'react'
import { Building2, ChevronDown, ChevronRight, Users } from 'lucide-react'
import api from '../api'
import LoadingSpinner from '../components/LoadingSpinner'
import ErrorAlert from '../components/ErrorAlert'
import { ROLE_COLORS, ROLE_LABELS } from '../context/UserContext'

function RoleBadge({ role }) {
  return (
    <span className={`text-[10px] font-medium px-1.5 py-0.5 rounded-full ${ROLE_COLORS[role] ?? 'bg-gray-100 text-gray-600'}`}>
      {ROLE_LABELS[role] ?? role}
    </span>
  )
}

function DepartmentCard({ dept }) {
  const [expanded, setExpanded] = useState(false)
  const [detail, setDetail]     = useState(null)
  const [loadingDetail, setLoadingDetail] = useState(false)

  const toggleExpand = () => {
    if (!expanded && !detail) {
      setLoadingDetail(true)
      api.get(`/departments/${dept.department_id}`)
        .then(r => setDetail(r.data))
        .catch(() => {})
        .finally(() => setLoadingDetail(false))
    }
    setExpanded(v => !v)
  }

  return (
    <div className="bg-white rounded-lg border border-gray-200 shadow-sm overflow-hidden">
      {/* Card header */}
      <button
        onClick={toggleExpand}
        className="w-full text-left px-5 py-4 flex items-center justify-between hover:bg-gray-50 transition-colors"
      >
        <div className="flex items-center gap-3">
          <div className="p-2 bg-indigo-50 rounded-lg shrink-0">
            <Building2 className="w-4 h-4 text-indigo-600" />
          </div>
          <div>
            <h3 className="text-sm font-semibold text-gray-900">{dept.department_name}</h3>
            {dept.description && (
              <p className="text-xs text-gray-500 mt-0.5">{dept.description}</p>
            )}
          </div>
        </div>
        <div className="flex items-center gap-4 shrink-0">
          <div className="text-right hidden sm:block">
            <p className="text-xs text-gray-500">{dept.team_count} teams · {dept.member_count} members</p>
            {dept.manager_name && (
              <p className="text-xs text-gray-400 mt-0.5">Head: {dept.manager_name}</p>
            )}
          </div>
          {expanded
            ? <ChevronDown className="w-4 h-4 text-gray-400" />
            : <ChevronRight className="w-4 h-4 text-gray-400" />
          }
        </div>
      </button>

      {/* Stats row */}
      <div className="px-5 pb-3 grid grid-cols-3 gap-3 sm:hidden">
        <div className="bg-gray-50 rounded-lg p-2 text-center border border-gray-100">
          <div className="text-lg font-bold text-gray-900">{dept.team_count}</div>
          <div className="text-[10px] text-gray-500">Teams</div>
        </div>
        <div className="bg-blue-50 rounded-lg p-2 text-center border border-blue-100">
          <div className="text-lg font-bold text-blue-600">{dept.member_count}</div>
          <div className="text-[10px] text-gray-500">Members</div>
        </div>
        <div className="bg-indigo-50 rounded-lg p-2 text-center border border-indigo-100">
          <div className="text-xs font-medium text-indigo-700 truncate">{dept.manager_name ?? '—'}</div>
          <div className="text-[10px] text-gray-500">Head</div>
        </div>
      </div>

      {/* Expanded detail */}
      {expanded && (
        <div className="border-t border-gray-100 px-5 py-4 bg-gray-50">
          {loadingDetail && (
            <p className="text-xs text-gray-400 py-2">Loading teams...</p>
          )}
          {detail && (
            <div className="space-y-4">
              {detail.teams.length === 0 && (
                <p className="text-xs text-gray-400">No teams in this department yet.</p>
              )}
              {detail.teams.map(team => (
                <div key={team.team_id} className="bg-white rounded-lg border border-gray-200 p-4">
                  <div className="flex items-center gap-2 mb-3">
                    <Users className="w-3.5 h-3.5 text-blue-500" />
                    <span className="text-sm font-semibold text-gray-900">{team.team_name}</span>
                    <span className="text-xs text-gray-400 ml-auto">{team.members.length} members</span>
                  </div>
                  {team.members.length > 0 ? (
                    <div className="space-y-1.5">
                      {team.members.map(m => (
                        <div key={m.user_id} className="flex items-center justify-between gap-2">
                          <span className="text-xs text-gray-700 truncate">
                            {m.full_name}
                            {m.role === 'lead' && (
                              <span className="ml-1.5 text-blue-500 font-semibold text-[10px]">★</span>
                            )}
                          </span>
                          <RoleBadge role={m.role} />
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-xs text-gray-400">No members</p>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  )
}

export default function Departments() {
  const [departments, setDepartments] = useState([])
  const [loading, setLoading]         = useState(true)
  const [error, setError]             = useState(null)

  useEffect(() => {
    api.get('/departments/')
      .then(r => setDepartments(Array.isArray(r.data) ? r.data : []))
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  if (loading) return <LoadingSpinner />
  if (error)   return <div className="p-6"><ErrorAlert message={error} /></div>

  return (
    <div className="p-6 space-y-5">
      <div>
        <h2 className="text-lg font-semibold text-gray-900">Departments</h2>
        <p className="text-sm text-gray-500 mt-0.5">{departments.length} departments · Click a card to expand teams and members</p>
      </div>

      <div className="space-y-3">
        {departments.map(dept => (
          <DepartmentCard key={dept.department_id} dept={dept} />
        ))}
        {departments.length === 0 && (
          <div className="py-12 text-center text-gray-400">No departments found</div>
        )}
      </div>
    </div>
  )
}

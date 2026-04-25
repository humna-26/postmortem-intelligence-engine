import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertTriangle, Activity, Clock, Shield, FileText, CheckSquare } from 'lucide-react'
import api from '../api'
import SeverityBadge from '../components/SeverityBadge'
import StatusBadge from '../components/StatusBadge'
import LoadingSpinner from '../components/LoadingSpinner'
import ErrorAlert from '../components/ErrorAlert'

const STAT_CONFIG = [
  { key: 'total_incidents',         label: 'Total Incidents', icon: AlertTriangle, color: 'text-gray-700',   borderColor: 'border-l-gray-400' },
  { key: 'active_incidents',        label: 'Active',          icon: Activity,      color: 'text-orange-600', borderColor: 'border-l-orange-500' },
  { key: 'p1_total',                label: 'P1 Critical',     icon: AlertTriangle, color: 'text-red-600',    borderColor: 'border-l-red-500' },
  { key: 'sla_breached_count',      label: 'SLA Breaches',    icon: Shield,        color: 'text-red-600',    borderColor: 'border-l-red-400' },
  { key: 'overall_avg_mttr_minutes',label: 'Avg MTTR (min)',  icon: Clock,         color: 'text-green-600',  borderColor: 'border-l-green-500' },
  { key: 'open_postmortems',        label: 'Open Postmortems',icon: FileText,      color: 'text-yellow-600', borderColor: 'border-l-yellow-500' },
]

function StatCard({ icon: Icon, label, value, color, borderColor }) {
  return (
    <div className={`bg-white border border-gray-200 border-l-4 ${borderColor} rounded-lg shadow-sm p-4 flex items-center gap-3`}>
      <div className={`p-2 rounded-lg bg-gray-50 shrink-0 ${color}`}>
        <Icon className="w-4 h-4" />
      </div>
      <div className="min-w-0">
        <p className="text-xs text-gray-500 font-medium">{label}</p>
        <p className={`text-xl font-bold mt-0.5 ${color}`}>{value ?? '—'}</p>
      </div>
    </div>
  )
}

export default function Dashboard() {
  const [summary, setSummary] = useState(null)
  const [incidents, setIncidents] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    Promise.all([
      api.get('/analytics/summary'),
      api.get('/incidents/', { params: { limit: 5 } }),
    ])
      .then(([s, i]) => {
        setSummary(s.data)
        setIncidents(i.data)
      })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  if (loading) return <LoadingSpinner />
  if (error) return <div className="p-6"><ErrorAlert message={error} /></div>

  return (
    <div className="p-6 space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-gray-900">Overview</h2>
        <p className="text-sm text-gray-500 mt-0.5">Real-time incident intelligence across all services</p>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-3 xl:grid-cols-6">
        {STAT_CONFIG.map(cfg => (
          <StatCard
            key={cfg.key}
            icon={cfg.icon}
            label={cfg.label}
            value={summary?.[cfg.key]}
            color={cfg.color}
            borderColor={cfg.borderColor}
          />
        ))}
      </div>

      <div>
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-sm font-semibold text-gray-900">Recent Incidents</h3>
          <Link to="/incidents" className="text-xs text-blue-600 hover:text-blue-700 font-medium">
            View all →
          </Link>
        </div>
        <div className="bg-white rounded-lg border border-gray-200 shadow-sm overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="bg-gray-50 border-b border-gray-200">
                <th className="px-4 py-3 text-left text-xs text-gray-500 font-semibold uppercase tracking-wide">ID</th>
                <th className="px-4 py-3 text-left text-xs text-gray-500 font-semibold uppercase tracking-wide">Title</th>
                <th className="px-4 py-3 text-left text-xs text-gray-500 font-semibold uppercase tracking-wide">Severity</th>
                <th className="px-4 py-3 text-left text-xs text-gray-500 font-semibold uppercase tracking-wide">Status</th>
                <th className="px-4 py-3 text-left text-xs text-gray-500 font-semibold uppercase tracking-wide">Service</th>
                <th className="px-4 py-3 text-left text-xs text-gray-500 font-semibold uppercase tracking-wide">Detected</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {incidents.length === 0 && (
                <tr><td colSpan={6} className="px-4 py-8 text-center text-gray-400">No incidents</td></tr>
              )}
              {incidents.map(inc => (
                <tr key={inc.incident_id} className="hover:bg-gray-50 transition-colors">
                  <td className="px-4 py-3 text-gray-400 text-xs font-mono">#{inc.incident_id}</td>
                  <td className="px-4 py-3">
                    <Link to={`/incidents/${inc.incident_id}`} className="text-gray-900 hover:text-blue-600 font-medium transition-colors">
                      {inc.title}
                    </Link>
                  </td>
                  <td className="px-4 py-3"><SeverityBadge severity={inc.severity} /></td>
                  <td className="px-4 py-3"><StatusBadge status={inc.status} /></td>
                  <td className="px-4 py-3 text-gray-600">{inc.service_name}</td>
                  <td className="px-4 py-3 text-gray-400 text-xs">{inc.detected_at ? new Date(inc.detected_at).toLocaleString() : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}

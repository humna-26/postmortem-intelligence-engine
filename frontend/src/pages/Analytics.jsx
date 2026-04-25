import { useEffect, useState } from 'react'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  PieChart, Pie, Cell, Legend
} from 'recharts'
import api from '../api'
import LoadingSpinner from '../components/LoadingSpinner'
import ErrorAlert from '../components/ErrorAlert'

const SEV_COLORS = { P1: '#dc2626', P2: '#ea580c', P3: '#ca8a04', P4: '#2563eb' }

const TOOLTIP_STYLE = {
  contentStyle: {
    background: '#ffffff',
    border: '1px solid #e5e7eb',
    borderRadius: '8px',
    boxShadow: '0 4px 6px -1px rgb(0 0 0 / 0.1)',
    color: '#111827',
    fontSize: '13px',
  },
  cursor: { fill: 'rgba(0,0,0,0.04)' },
}

export default function Analytics() {
  const [summary, setSummary] = useState(null)
  const [mttr, setMttr] = useState([])
  const [sla, setSla] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    Promise.all([
      api.get('/analytics/summary'),
      api.get('/analytics/mttr-by-severity'),
      api.get('/analytics/sla-compliance'),
    ])
      .then(([s, m, sl]) => { setSummary(s.data); setMttr(m.data); setSla(sl.data) })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  if (loading) return <LoadingSpinner />
  if (error) return <div className="p-6"><ErrorAlert message={error} /></div>

  const severityData = summary ? [
    { name: 'P1', count: summary.p1_total, fill: '#fca5a5' },
    { name: 'P2', count: summary.p2_total, fill: '#fdba74' },
    { name: 'P3', count: summary.p3_total, fill: '#fde047' },
    { name: 'P4', count: summary.p4_total, fill: '#93c5fd' },
  ] : []

  const slaMet = sla.filter(r => r.resolve_sla_met === true).length
  const slaMissed = sla.filter(r => r.resolve_sla_met === false).length
  const slaPieData = [
    { name: `Met: ${slaMet}`, value: slaMet, fill: '#16a34a' },
    { name: `Missed: ${slaMissed}`, value: slaMissed, fill: '#dc2626' },
  ]

  const MTTR_COLORS = { P1: '#fca5a5', P2: '#fdba74', P3: '#fde047', P4: '#93c5fd' }

  const cardCls = 'bg-white rounded-lg border border-gray-200 shadow-sm p-5'

  return (
    <div className="p-6 space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-gray-900">Analytics</h2>
        <p className="text-sm text-gray-500 mt-0.5">Performance metrics and incident trends</p>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        {/* Incidents by Severity */}
        <div className={cardCls}>
          <h3 className="text-sm font-semibold text-gray-900 mb-4">Incidents by Severity</h3>
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={severityData} barCategoryGap="40%">
              <CartesianGrid strokeDasharray="3 3" stroke="#f3f4f6" vertical={false} />
              <XAxis dataKey="name" tick={{ fill: '#6b7280', fontSize: 12 }} axisLine={false} tickLine={false} />
              <YAxis tick={{ fill: '#6b7280', fontSize: 12 }} axisLine={false} tickLine={false} />
              <Tooltip {...TOOLTIP_STYLE} />
              <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                {severityData.map(entry => (
                  <Cell key={entry.name} fill={entry.fill} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

        {/* MTTR by Severity */}
        <div className={cardCls}>
          <h3 className="text-sm font-semibold text-gray-900 mb-4">Avg MTTR by Severity (minutes)</h3>
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={mttr} barCategoryGap="40%">
              <CartesianGrid strokeDasharray="3 3" stroke="#f3f4f6" vertical={false} />
              <XAxis dataKey="severity" tick={{ fill: '#6b7280', fontSize: 12 }} axisLine={false} tickLine={false} />
              <YAxis tick={{ fill: '#6b7280', fontSize: 12 }} axisLine={false} tickLine={false} />
              <Tooltip {...TOOLTIP_STYLE} formatter={(val) => [`${val} min`, 'Avg MTTR']} />
              <Bar dataKey="avg_mttr_minutes" radius={[6, 6, 0, 0]}>
                {mttr.map(entry => (
                  <Cell key={entry.severity} fill={MTTR_COLORS[entry.severity] || '#93c5fd'} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

        {/* SLA Pie */}
        <div className={cardCls}>
          <h3 className="text-sm font-semibold text-gray-900 mb-4">SLA Compliance</h3>
          {sla.length === 0 ? (
            <p className="text-gray-400 text-sm text-center py-10">No SLA data available</p>
          ) : (
            <ResponsiveContainer width="100%" height={220}>
              <PieChart>
                <Pie
                  data={slaPieData}
                  dataKey="value"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  outerRadius={85}
                  innerRadius={45}
                  paddingAngle={3}
                >
                  {slaPieData.map(entry => (
                    <Cell key={entry.name} fill={entry.fill} />
                  ))}
                </Pie>
                <Tooltip contentStyle={TOOLTIP_STYLE.contentStyle} />
                <Legend
                  verticalAlign="bottom"
                  iconType="circle"
                  iconSize={10}
                  wrapperStyle={{ color: '#6b7280', fontSize: '13px', paddingTop: '12px', display: 'flex', gap: '24px', justifyContent: 'center' }}
                />
              </PieChart>
            </ResponsiveContainer>
          )}
        </div>

        {/* Summary Table */}
        <div className={cardCls}>
          <h3 className="text-sm font-semibold text-gray-900 mb-4">Summary</h3>
          {summary && (
            <div className="divide-y divide-gray-100">
              {[
                ['Total Incidents',      summary.total_incidents],
                ['Active Incidents',     summary.active_incidents],
                ['Closed Incidents',     summary.closed_incidents],
                ['SLA Breaches',         summary.sla_breached_count],
                ['Avg MTTR',             summary.overall_avg_mttr_minutes ? `${summary.overall_avg_mttr_minutes} min` : '—'],
                ['Open Postmortems',     summary.open_postmortems],
                ['Overdue Action Items', summary.overdue_action_items],
              ].map(([label, value]) => (
                <div key={label} className="flex justify-between items-center py-2.5">
                  <span className="text-sm text-gray-600">{label}</span>
                  <span className="text-sm font-semibold text-gray-900">{value ?? '—'}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

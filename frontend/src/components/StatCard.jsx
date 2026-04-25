export default function StatCard({ title, value, subtitle, icon: Icon, color = 'text-blue-600', borderColor = 'border-blue-500', loading }) {
  return (
    <div className={`bg-white border border-gray-200 border-l-4 ${borderColor} rounded-lg shadow-sm p-4 flex items-center gap-4`}>
      {Icon && (
        <div className={`p-2.5 rounded-lg bg-gray-50 ${color} shrink-0`}>
          <Icon className="w-5 h-5" />
        </div>
      )}
      <div className="flex-1 min-w-0">
        <p className="text-xs font-medium text-gray-500 uppercase tracking-wider">{title}</p>
        {loading ? (
          <div className="h-7 w-20 bg-gray-100 rounded animate-pulse mt-1" />
        ) : (
          <p className={`text-2xl font-bold mt-0.5 ${color}`}>{value ?? '—'}</p>
        )}
        {subtitle && <p className="text-gray-400 text-xs mt-0.5">{subtitle}</p>}
      </div>
    </div>
  )
}

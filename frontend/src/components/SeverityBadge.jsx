export default function SeverityBadge({ severity }) {
  const cls = {
    P1: 'bg-red-100 text-red-700',
    P2: 'bg-orange-100 text-orange-700',
    P3: 'bg-yellow-100 text-yellow-800',
    P4: 'bg-blue-100 text-blue-700',
  }[severity] || 'bg-gray-100 text-gray-600'

  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-semibold ${cls}`}>
      {severity}
    </span>
  )
}

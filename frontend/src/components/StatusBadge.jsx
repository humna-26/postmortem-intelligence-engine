export default function StatusBadge({ status }) {
  const cls = {
    open:          'bg-red-100 text-red-700',
    acknowledged:  'bg-orange-100 text-orange-700',
    investigating: 'bg-yellow-100 text-yellow-800',
    resolved:      'bg-green-100 text-green-700',
    closed:        'bg-gray-100 text-gray-600',
  }[status] || 'bg-gray-100 text-gray-600'

  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium capitalize ${cls}`}>
      {status}
    </span>
  )
}

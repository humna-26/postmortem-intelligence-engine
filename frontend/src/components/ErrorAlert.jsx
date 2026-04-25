import { AlertCircle } from 'lucide-react'

export default function ErrorAlert({ message }) {
  return (
    <div className="flex items-start gap-3 p-4 rounded-lg bg-red-50 border border-red-200 text-red-700">
      <AlertCircle className="w-5 h-5 mt-0.5 shrink-0 text-red-500" />
      <p className="text-sm">{message || 'Something went wrong.'}</p>
    </div>
  )
}

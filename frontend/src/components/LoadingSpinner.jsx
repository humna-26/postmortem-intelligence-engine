export default function LoadingSpinner({ className = '' }) {
  return (
    <div className={`flex items-center justify-center p-12 ${className}`}>
      <div className="w-8 h-8 border-2 border-gray-200 border-t-green-500 rounded-full animate-spin" />
    </div>
  )
}

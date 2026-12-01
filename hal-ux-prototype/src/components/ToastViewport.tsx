import { AlertTriangle, Check, Info, X } from 'lucide-react'
import { useApp } from '../context/AppContext'

export function ToastViewport() {
  const { toasts, dismissToast } = useApp()

  return (
    <div className="toast-viewport" aria-live="polite" aria-atomic="true">
      {toasts.map((toast) => (
        <div className={`toast toast--${toast.tone}`} key={toast.id}>
          <span className="toast__icon">
            {toast.tone === 'success' && <Check size={15} />}
            {toast.tone === 'info' && <Info size={15} />}
            {toast.tone === 'warning' && <AlertTriangle size={15} />}
          </span>
          <span>{toast.message}</span>
          <button onClick={() => dismissToast(toast.id)} aria-label="Dismiss notification">
            <X size={14} />
          </button>
        </div>
      ))}
    </div>
  )
}

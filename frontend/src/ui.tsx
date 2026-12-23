import { useEffect, useRef, type ReactNode } from 'react'
import { AlertCircle, Sparkles, Utensils, X } from 'lucide-react'

export function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <div className={compact ? 'brand brand-compact' : 'brand'}>
      <span className="brand-mark" aria-hidden><Utensils size={18} strokeWidth={2.2} /><Sparkles size={11} fill="currentColor" /></span>
      <span className="brand-wordmark">Twiggy <strong>Genie</strong></span>
    </div>
  )
}

export function Notice({ children }: { children: ReactNode }) {
  return <div className="notice" role="alert"><AlertCircle size={17} /><span>{children}</span></div>
}

export function Empty({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) {
  return <div className="empty"><span className="empty-icon">{icon}</span><strong>{title}</strong><p>{children}</p></div>
}

export function Dialog({ title, close, children }: { title: string; close: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current
    dialog?.showModal()
    return () => { dialog?.close() }
  }, [])
  return (
    <dialog ref={ref} onCancel={(event) => { event.preventDefault(); close() }} aria-label={title}>
      <div className="dialog-body">
        <div className="dialog-heading">
          <h2>{title}</h2>
          <button className="icon-button" aria-label="Close" onClick={close}><X size={20} /></button>
        </div>
        {children}
      </div>
    </dialog>
  )
}

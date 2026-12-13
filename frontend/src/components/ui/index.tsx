import { createContext, useCallback, useContext, useEffect, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from 'react'
import type { CaseStatus, ValueStatus } from '../../types/api'
import { ApiError } from '../../api'
import './ui.css'

type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' | 'link'; size?: 'sm' | 'md' }
export function Button({ variant = 'secondary', size = 'md', className = '', ...rest }: BtnProps) {
  return <button {...rest} className={`btn btn-${variant} btn-${size} ${className}`} />
}

export function Card({ children, className = '', title }: { children: ReactNode; className?: string; title?: ReactNode }) {
  return <section className={`card ${className}`}>{title && <h3 className="card-title">{title}</h3>}{children}</section>
}

export function PageTitle({ children, extra }: { children: ReactNode; extra?: ReactNode }) {
  return <div className="page-title-row"><h1 className="page-title">{children}</h1>{extra}</div>
}

export const STATUS_LABEL: Record<CaseStatus, string> = {
  queued: 'Queued', processing: 'Processing', ready_for_review: 'Ready for review', failed: 'Failed',
  dentist_approval: 'Dentist approval', exported: 'Exported',
}
export function StatusChip({ status, reason, count, className = '' }: { status: CaseStatus; reason?: string | null; count?: number; className?: string }) {
  return (
    <span className={`chip chip-${status} ${className}`}>
      {STATUS_LABEL[status]}{reason ? ` – ${reason}` : ''}{count !== undefined && <b> {count}</b>}
    </span>
  )
}

const VALUE_LABEL: Record<ValueStatus, string> = { measured: 'measured', estimated: 'estimated', low_confidence: 'low confidence', unavailable: 'unavailable' }
export function ValueBadge({ status }: { status: ValueStatus }) {
  return <span className={`vbadge vbadge-${status}`}>{VALUE_LABEL[status]}</span>
}

export function Alert({ children, kind = 'amber' }: { children: ReactNode; kind?: 'amber' | 'red' | 'teal' | 'grey' }) {
  return <div className={`alert alert-${kind}`} role={kind === 'red' ? 'alert' : undefined}>{children}</div>
}

export function ProgressBar({ value }: { value: number }) {
  return <div className="progress" role="progressbar" aria-valuenow={Math.round(value * 100)} aria-valuemin={0} aria-valuemax={100}><i style={{ width: `${Math.max(0, Math.min(1, value)) * 100}%` }} /></div>
}

export function Pill({ children, kind = 'amber' }: { children: ReactNode; kind?: 'amber' | 'teal' | 'grey' | 'green' }) {
  return <span className={`pill pill-${kind}`}>{children}</span>
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: ReactNode }) {
  return <label className="field"><span className="field-label">{label}</span>{children}{hint && <span className="field-hint">{hint}</span>}</label>
}

export function NotInPoc({ children = 'This feature is not part of the POC. The screen is shown as in the prototype; its actions call stub endpoints.' }: { children?: ReactNode }) {
  return <div className="not-in-poc"><b>Not part of the POC.</b> {children}</div>
}

export function MockNotice() {
  return <div className="mock-notice">Mock data: values come from a browser stand-in, not the model or the analysis methods.</div>
}

export function Spinner({ label = 'Loading…' }: { label?: string }) {
  return <div className="spinner" role="status"><i />{label}</div>
}

// ---------- toasts ----------
type Toast = { id: number; text: string; kind: 'info' | 'error' | 'stub' }
const ToastCtx = createContext<(text: string, kind?: Toast['kind']) => void>(() => {})
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([])
  const n = useRef(0)
  const show = useCallback((text: string, kind: Toast['kind'] = 'info') => {
    const id = ++n.current
    setItems(t => [...t, { id, text, kind }])
    setTimeout(() => setItems(t => t.filter(x => x.id !== id)), 4200)
  }, [])
  return (
    <ToastCtx.Provider value={show}>
      {children}
      <div className="toasts" aria-live="polite">{items.map(t => <div key={t.id} className={`toast toast-${t.kind}`}>{t.text}</div>)}</div>
    </ToastCtx.Provider>
  )
}
export const useToast = () => useContext(ToastCtx)

/** Runs an API action and turns errors into toasts (501 not_in_poc gets its own wording). */
export function useAction() {
  const toast = useToast()
  return useCallback(async <T,>(fn: () => Promise<T>, ok?: string): Promise<T | undefined> => {
    try {
      const r = await fn()
      if (ok) toast(ok)
      return r
    } catch (e) {
      if (e instanceof ApiError && e.notInPoc) toast(`Not part of the POC: ${e.message} (stub endpoint returned 501)`, 'stub')
      else toast(e instanceof Error ? e.message : String(e), 'error')
      return undefined
    }
  }, [toast])
}

/** Loads data once (and on deps change); `reload` re-fetches. Optional polling interval. */
export function useLoad<T>(fn: () => Promise<T>, deps: unknown[], pollMs?: number | ((d: T | undefined) => number | null)) {
  const [data, setData] = useState<T>()
  const [error, setError] = useState<Error | null>(null)
  const [loading, setLoading] = useState(true)
  const [tick, setTick] = useState(0)
  const latest = useRef<T | undefined>(undefined)
  useEffect(() => {
    let alive = true
    let timer: ReturnType<typeof setTimeout> | undefined
    const run = (first: boolean) => {
      if (first) setLoading(true)
      fn().then(d => { if (!alive) return; latest.current = d; setData(d); setError(null) })
        .catch(e => alive && setError(e))
        .finally(() => {
          if (!alive) return
          setLoading(false)
          const ms = typeof pollMs === 'function' ? pollMs(latest.current) : pollMs
          if (ms) timer = setTimeout(() => run(false), ms)
        })
    }
    run(true)
    return () => { alive = false; clearTimeout(timer) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick])
  return { data, error, loading, reload: () => setTick(t => t + 1), setData }
}

export function relTime(isoStr: string, now = Date.now()): string {
  const s = Math.round((now - new Date(isoStr).getTime()) / 1000)
  if (s < 45) return 'just now'
  if (s < 3600) return `${Math.max(1, Math.round(s / 60))} min ago`
  if (s < 86400) return `${Math.round(s / 3600)} h ago`
  return `${Math.round(s / 86400)} d ago`
}

export function bytes(n: number): string {
  if (n < 1024) return `${n} B`
  if (n < 1024 ** 2) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / 1024 ** 2).toFixed(1)} MB`
}

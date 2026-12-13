import { useRef, useState, type DragEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, ApiError } from '../api'
import { Alert, Button, Card, Field, PageTitle, ProgressBar, bytes, useToast } from '../components/ui'
import { ALL_FDI, jawFromFileName, jawOfFdi } from '../lib/fdi'
import type { Jaw } from '../types/api'
import './pages.css'

const MAX_BYTES = 100 * 1024 * 1024
const EXT = ['stl', 'ply', 'obj']
export const RESTORATIONS = [['single_crown', 'Single crown'], ['bridge', 'Bridge'], ['inlay_onlay', 'Inlay / onlay'], ['veneer', 'Veneer']]
export const MATERIALS = [['metal', 'Metal'], ['zirconia', 'Zirconia'], ['pfm', 'PFM'], ['emax', 'Lithium disilicate']]
export const SHADES = ['A1', 'A2', 'A3', 'A3.5', 'A4', 'B1', 'B2', 'B3', 'B4', 'C1', 'C2', 'C3', 'C4', 'D2', 'D3', 'D4']

interface Picked { file: File; jaw: Jaw | ''; error: string | null }

/** S2 CaseFormPage: 1–2 scans with a jaw selector each (decision #9), then the four required fields. */
export function CaseFormPage() {
  const nav = useNavigate()
  const toast = useToast()
  const input = useRef<HTMLInputElement>(null)
  const [files, setFiles] = useState<Picked[]>([])
  const [over, setOver] = useState(false)
  const [fdi, setFdi] = useState(36)
  const [restoration, setRestoration] = useState('single_crown')
  const [material, setMaterial] = useState('metal')
  const [shade, setShade] = useState('A1')
  const [progress, setProgress] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)

  function add(list: FileList | File[]) {
    setError(null)
    const next = [...files]
    for (const f of Array.from(list)) {
      if (next.length >= 2) { setError('A case takes at most two scans (one upper, one lower).'); break }
      const ext = f.name.split('.').pop()?.toLowerCase() ?? ''
      const err = !EXT.includes(ext) ? 'Unsupported format. Use STL, PLY or OBJ.' : f.size > MAX_BYTES ? `File is ${bytes(f.size)}; the limit is 100 MB.` : f.size === 0 ? 'File is empty.' : null
      let jaw: Jaw | '' = jawFromFileName(f.name) ?? ''
      if (jaw && next.some(p => p.jaw === jaw)) jaw = ''
      next.push({ file: f, jaw, error: err })
    }
    setFiles(next)
  }
  const onDrop = (e: DragEvent) => { e.preventDefault(); setOver(false); add(e.dataTransfer.files) }

  const jaws = files.map(f => f.jaw)
  const problems: string[] = []
  if (files.some(f => f.error)) problems.push('Remove the files with errors.')
  if (files.some(f => !f.jaw)) problems.push('Choose the jaw of each scan.')
  if (new Set(jaws).size !== jaws.length) problems.push('Each scan needs a different jaw.')
  if (files.length && !files.some(f => f.jaw === jawOfFdi(fdi))) problems.push(`Tooth ${fdi} is in the ${jawOfFdi(fdi)} jaw: upload a ${jawOfFdi(fdi)} scan or pick another tooth.`)
  const valid = files.length > 0 && problems.length === 0

  async function submit() {
    if (!valid) { setError(files.length ? problems[0] : 'Choose a scan file first.'); return }
    setProgress(0); setError(null)
    try {
      const c = await api.createCase({ files: files.map(f => f.file), jaws: jaws as Jaw[], target_fdi: fdi, restoration, material, shade }, setProgress)
      toast(`Case #${c.case_number} created. Segmentation has started.`)
      nav('/dashboard')
    } catch (e) {
      setProgress(null)
      // CaseFormPage.showFileError / showQuotaError
      setError(e instanceof ApiError && e.code === 'quota_exceeded' ? 'Your plan allowance is used up for this month.' : e instanceof Error ? e.message : String(e))
    }
  }

  return (
    <div className="page">
      <PageTitle>New case</PageTitle>
      <Card className="upload-card">
        <div className={`dropzone ${over ? 'over' : ''}`} onDragOver={e => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)} onDrop={onDrop}>
          <div className="up-icon" aria-hidden>
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"><path d="M12 19V5M5 12l7-7 7 7" /></svg>
          </div>
          <h3>Upload a scan file</h3>
          <p>Drag and drop your intraoral or model scan, or browse files</p>
          <p className="formats">STL · PLY · OBJ · Up to 100 MB · one upper and/or one lower scan</p>
          <Button onClick={() => input.current?.click()} disabled={files.length >= 2}>Browse files</Button>
          <input ref={input} type="file" accept=".stl,.ply,.obj" multiple hidden onChange={e => { e.target.files && add(e.target.files); e.target.value = '' }} />
          {files.length === 0 ? <div className="none">No file selected</div> : (
            <div className="file-rows">
              {files.map((p, i) => (
                <div className="file-row" key={i}>
                  <div><b>{p.file.name}</b></div>
                  <div className="meta">{bytes(p.file.size)} · {p.file.name.split('.').pop()?.toUpperCase()}</div>
                  <select aria-label={`Jaw of ${p.file.name}`} value={p.jaw} onChange={e => setFiles(fs => fs.map((x, j) => j === i ? { ...x, jaw: e.target.value as Jaw } : x))}>
                    <option value="">Jaw…</option><option value="upper">Upper jaw</option><option value="lower">Lower jaw</option>
                  </select>
                  <Button size="sm" onClick={() => setFiles(fs => fs.filter((_, j) => j !== i))}>Remove</Button>
                  {p.error && <div className="err">{p.error}</div>}
                </div>
              ))}
            </div>
          )}
        </div>
        <div className="form-grid">
          <Field label="Tooth number (FDI)">
            <select value={fdi} onChange={e => setFdi(+e.target.value)}>{ALL_FDI.map(n => <option key={n} value={n}>{n}</option>)}</select>
          </Field>
          <Field label="Restoration type">
            <select value={restoration} onChange={e => setRestoration(e.target.value)}>{RESTORATIONS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
          </Field>
          <Field label="Material">
            <select value={material} onChange={e => setMaterial(e.target.value)}>{MATERIALS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
          </Field>
          <Field label="Shade">
            <select value={shade} onChange={e => setShade(e.target.value)}>{SHADES.map(s => <option key={s}>{s}</option>)}</select>
          </Field>
        </div>
        <div className="form-foot">
          <p className="caption">Submitting a valid case starts crown design automatically. All four fields are required.</p>
          {error && <div style={{ marginBottom: 10 }}><Alert kind="red">{error}</Alert></div>}
          {!error && files.length > 0 && problems[0] && <div style={{ marginBottom: 10 }}><Alert>{problems[0]}</Alert></div>}
          <Button variant="primary" onClick={submit} disabled={progress !== null}>{progress !== null ? 'Uploading…' : 'Submit case'}</Button>
          {progress !== null && <div className="upload-progress"><ProgressBar value={progress} /></div>}
        </div>
      </Card>
    </div>
  )
}

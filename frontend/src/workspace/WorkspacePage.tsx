import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { Alert, Button, ProgressBar, Spinner, useAction, useLoad, useToast } from '../components/ui'
import { ViewerCanvas, useCaseScans } from '../viewer/ViewerCanvas'
import type { ViewerEngine } from '../viewer/ViewerEngine'
import { jawOfFdi } from '../lib/fdi'
import type { AnalysisBundle, Case, Vec3 } from '../types/api'
import { CrownStep, ExportStep, MarginStep, SegmentStep } from './StepPanels'
import { RightPanel, StatusTracker } from './RightPanel'
import './workspace.css'

export type Step = 'segment' | 'margin' | 'crown' | 'export'
const STEPS: { key: Step; label: string }[] = [
  { key: 'segment', label: '1 · Segment' }, { key: 'margin', label: '2 · Margin' }, { key: 'crown', label: '3 · Crown' }, { key: 'export', label: '4 · Export' },
]
export type MapMode = 'none' | 'confidence' | 'undercut'

const STAGE: Record<string, string> = {
  waiting_for_gpu: 'Queued: waiting for a GPU worker', loading_model: 'Loading the model', segmenting: 'Segmenting teeth', saving: 'Saving results', done: 'Done',
}

/** S3–S6: the 4-step crown workspace (ViewerPage + CaseDetailPage + ExportPanel). */
export function WorkspacePage() {
  const { id = '' } = useParams()
  const [sp, setSp] = useSearchParams()
  const step = (sp.get('step') as Step) || 'segment'
  const nav = useNavigate()
  const act = useAction()
  const toast = useToast()
  const kase = useLoad(() => api.getCase(id), [id], d => (d && ['queued', 'processing'].includes(d.status) ? 2000 : null))
  const c = kase.data
  const segDone = !!c && !['queued', 'processing'].includes(c.status) && c.jobs.segmentation?.status !== 'failed'
  const analysis = useLoad<AnalysisBundle | undefined>(() => (segDone ? api.getAnalysis(id) : Promise.resolve(undefined)), [id, segDone])
  const { scans, error: scanError } = useCaseScans(c)
  const engine = useRef<ViewerEngine | null>(null)
  const [engineReady, setEngineReady] = useState(false)

  const [selected, setSelected] = useState<number | null>(null)
  const [mapOn, setMapOn] = useState(false)
  const [segColors, setSegColors] = useState(false)
  const [rawLabels, setRawLabels] = useState(false)
  const [gumOn, setGumOn] = useState(false)
  const [visible, setVisible] = useState({ upper: true, lower: true })
  const [measure, setMeasure] = useState<{ on: boolean; mm: number | null }>({ on: false, mm: null })
  const [editMargin, setEditMargin] = useState(false)
  const [marginDraft, setMarginDraft] = useState<Vec3[] | null>(null)
  const [marginHistory, setMarginHistory] = useState<Vec3[][]>([])

  useEffect(() => { if (c && selected === null) setSelected(c.target_fdi) }, [c, selected])
  const confirmed = !!c && (c.target_confirmed ?? Object.values(analysis.data?.jobs ?? {}).some(Boolean))
  const stepEnabled = (s: Step) => s === 'segment' || (segDone && confirmed)
  const go = (s: Step) => {
    setEditMargin(false); setMeasure({ on: false, mm: null })
    if (step === 'margin' && s !== 'margin') { setVisible({ upper: true, lower: true }); engine.current?.view('front') }
    setSp({ step: s }, { replace: true })
  }
  useEffect(() => { if (c && !stepEnabled(step) && !kase.loading) go('segment') }, [c, step, confirmed]) // eslint-disable-line

  const mapMode: MapMode = !mapOn ? 'none' : step === 'segment' ? 'confidence' : 'undercut'
  const a = analysis.data

  // ---------- push state into the engine ----------
  const onReady = useCallback((e: ViewerEngine) => {
    engine.current = e
    e.onPick = p => { if (p.fdi) setSelected(p.fdi); else toast('That point is on the gum. Click a tooth to select it.') }
    e.onMeasure = mm => setMeasure(m => ({ ...m, mm }))
    e.onMarginChange = pts => { setMarginDraft(cur => { setMarginHistory(h => [...h, cur ?? []]); return pts }) }
    setEngineReady(true)
  }, [toast])

  useEffect(() => {
    if (!engineReady || !scans) return
    engine.current!.setScans(scans.map(s => ({ id: s.scanId, jaw: s.jaw, geometry: s.geometry, labels: s.labels, excluded: s.excluded })))
  }, [engineReady, scans])
  useEffect(() => { scans?.forEach(s => engine.current?.setLabels(s.scanId, rawLabels && s.labelsRaw ? s.labelsRaw : s.labels)) }, [rawLabels, scans])
  useEffect(() => { engine.current?.setTarget(selected) }, [selected, scans, engineReady])
  useEffect(() => { engine.current?.setColorMode(segColors ? 'segmentation' : 'prototype') }, [segColors, engineReady])
  useEffect(() => { engine.current?.setVisible('upper', visible.upper); engine.current?.setVisible('lower', visible.lower) }, [visible, scans])
  useEffect(() => { engine.current?.setInteraction(editMargin ? 'edit-margin' : measure.on ? 'measure' : 'select') }, [editMargin, measure.on, engineReady])

  // colour map field
  useEffect(() => {
    const e = engine.current
    if (!e || !scans) return
    let alive = true
    if (mapMode === 'confidence') {
      const s = scans.find(x => x.jaw === (selected ? jawOfFdi(selected) : 'lower')) ?? scans[0]
      if (s?.confidence) {
        // confidence 0..1 mapped so 1 = blue (sure), 0 = red: values -0.1..0.1 in legend units
        const v = new Float32Array(s.confidence.length)
        s.confidence.forEach((x, i) => (v[i] = s.labels && s.labels[i] === 0 ? NaN : 0.1 - 0.2 * x))
        e.setScalarField({ scanId: s.scanId, values: v, min: -0.1, max: 0.1 })
      } else e.setScalarField(null)
    } else if (mapMode === 'undercut' && a?.undercut?.values.depth_field_url) {
      const scanId = a.undercut.values.scan_id ?? scans.find(x => x.jaw === jawOfFdi(c!.target_fdi))?.scanId
      fetch(a.undercut.values.depth_field_url, { credentials: 'include' }).then(r => r.arrayBuffer()).then(b => {
        if (alive && scanId) e.setScalarField({ scanId, values: new Float32Array(b), min: -0.1, max: 0.1 })
      }).catch(() => e.setScalarField(null))
    } else e.setScalarField(null)
    return () => { alive = false }
  }, [mapMode, scans, a, selected, c, engineReady])

  // close-up of the target tooth when the margin step opens (whole arch again via Views)
  useEffect(() => {
    if (step === 'margin' && scans && c) {
      // hide the opposing jaw so the prepared tooth is visible (Model list can bring it back)
      const jaw = jawOfFdi(c.target_fdi)
      setVisible({ upper: jaw === 'upper', lower: jaw === 'lower' })
      engine.current?.focusTooth(c.target_fdi)
    }
  }, [step, scans, c?.target_fdi, engineReady]) // eslint-disable-line

  // overlays per step
  const targetScan = useMemo(() => (c ? scans?.find(s => s.jaw === jawOfFdi(c.target_fdi)) : undefined), [scans, c])
  const marginPts = marginDraft ?? a?.margin?.values.control_points ?? null
  useEffect(() => {
    const e = engine.current
    if (!e) return
    const showMargin = (step === 'margin' || step === 'crown') && a?.margin?.status !== 'unavailable'
    e.setMargin(showMargin ? marginPts : null, targetScan?.scanId ?? '')
    const ins = a?.insertion
    e.setArrow(step === 'margin' && ins && ins.status !== 'unavailable' ? ins.values.origin ?? null : null, ins?.values.direction)
    const gl = a?.gumline?.values.loops?.[0]?.points
    e.setGumLine(gumOn && gl ? gl : null)
    const ct = a?.contacts?.values
    e.setMarker(step === 'margin' && ct?.mesial.location ? ct.mesial.location : null, 'mesial', '#7c3aed')
    e.setMarker(step === 'margin' && ct?.distal.location ? ct.distal.location : null, 'distal', '#d97706')
  }, [step, a, marginPts, gumOn, targetScan, engineReady, scans])

  // ---------- actions ----------
  async function confirmTarget() {
    if (!c || selected === null) return
    const r = await act(() => api.confirmTarget(c.case_id, selected), selected === c.target_fdi ? `Target tooth ${selected} confirmed.` : `Target changed to ${selected}. The override is logged.`)
    if (r) { kase.setData(r); setMarginDraft(null); setMarginHistory([]); analysis.reload() }
  }
  async function saveMargin() {
    if (!c || !marginDraft) { setEditMargin(false); return }
    const r = await act(() => api.saveMargin(c.latest_design?.design_id ?? `d-${c.case_id}`, marginDraft), 'Margin saved as a new version. The edit is logged.')
    if (r) { setEditMargin(false); setMarginDraft(null); setMarginHistory([]); kase.reload(); analysis.reload() }
  }
  function undoMargin() {
    if (!marginHistory.length) { setMarginDraft(null); return }
    const prev = marginHistory[marginHistory.length - 1]
    setMarginHistory(h => h.slice(0, -1))
    setMarginDraft(prev.length ? prev : null)
  }

  if (kase.error) return <div className="page"><Alert kind="red">{kase.error.message}</Alert><p><Button onClick={() => nav('/dashboard')}>Back to dashboard</Button></p></div>
  if (!c) return <div className="workspace"><div className="ws-left" /><div className="ws-center"><div className="viewer-msg"><Spinner /></div></div><div className="ws-right" /></div>

  const progress = c.jobs.segmentation?.progress
  const running = c.status === 'queued' || c.status === 'processing'
  const segFailed = c.jobs.segmentation?.status === 'failed'

  return (
    <div className="workspace">
      <aside className="ws-left">
        {step === 'segment' && <SegmentStep c={c} scans={scans} selected={selected} setSelected={setSelected} confirmed={confirmed} onConfirm={confirmTarget}
          running={running} rawLabels={rawLabels} setRawLabels={setRawLabels} segColors={segColors} setSegColors={setSegColors}
          gumOn={gumOn} setGumOn={setGumOn} analysis={a} />}
        {step === 'margin' && <MarginStep c={c} analysis={a} loading={analysis.loading} editing={editMargin} dirty={!!marginDraft}
          onEdit={() => { setMeasure({ on: false, mm: null }); setEditMargin(true) }} onSave={saveMargin} onCancel={() => { setEditMargin(false); setMarginDraft(null); setMarginHistory([]) }}
          onUndo={undoMargin} canUndo={!!marginDraft} mapOn={mapOn} setMapOn={setMapOn}
          onRerun={async () => { await act(() => api.runAnalysis(c.case_id), 'Analysis queued again.'); analysis.reload() }} />}
        {step === 'crown' && <CrownStep c={c} />}
        {step === 'export' && <ExportStep c={c} selected={selected ?? c.target_fdi} onReport={() => nav(`/cases/${c.case_id}/report`)} onExported={kase.reload} />}
      </aside>

      <section className="ws-center">
        <ViewerCanvas onReady={onReady} />
        <div className="ws-top">
          <div className={`measure-bar ${measure.on ? 'on' : ''}`}>
            <button className="measure-toggle" onClick={() => { setEditMargin(false); setMeasure(m => ({ on: !m.on, mm: null })) }}>Measure</button>
            <span className="measure-val">Distance: {measure.mm === null ? '—' : measure.mm.toFixed(2)} mm</span>
            <button className="btn-link btn" onClick={() => setMeasure({ on: false, mm: null })}>Done</button>
          </div>
          <StatusTracker status={c.status} />
        </div>
        {(running || !scans || scanError || segFailed) && (
          <div className="viewer-msg">
            {scanError ? <Alert kind="red">{scanError}</Alert>
              : segFailed ? <Alert kind="red">Segmentation failed: {c.jobs.segmentation?.error ?? c.status_reason ?? 'unknown error'}</Alert>
              : running ? (
                <div className="run-card">
                  <b>{STAGE[progress?.stage ?? (c.status === 'queued' ? 'waiting_for_gpu' : 'segmenting')] ?? progress?.stage}</b>
                  <ProgressBar value={progress?.fraction ?? (c.status === 'queued' ? 0 : 0.1)} />
                  <span className="caption">The case opens for review when segmentation is done.</span>
                </div>
              ) : <Spinner label="Loading scans…" />}
          </div>
        )}
        {measure.on && <div className="hint-chip">Click two points on the surface to measure.</div>}
        {editMargin && <div className="hint-chip">Drag the margin points along the tooth, then Save.</div>}
        <div className="selected-chip">Selected tooth: FDI <b>{selected ?? '—'}</b></div>
        <div className="step-bar">
          {STEPS.map(s => (
            <button key={s.key} className={`step-btn ${s.key === step ? 'active' : ''}`} disabled={!stepEnabled(s.key)}
              title={stepEnabled(s.key) ? undefined : segDone ? 'Confirm the target tooth first' : 'Available when segmentation is done'} onClick={() => go(s.key)}>{s.label}</button>
          ))}
        </div>
      </section>

      <RightPanel c={c} mapOn={mapOn} setMapOn={setMapOn} mapMode={mapMode} onView={v => engine.current?.view(v)}
        visible={visible} setVisible={setVisible} jaws={(scans ?? []).map(s => s.jaw)} />
    </div>
  )
}

export type { Case }

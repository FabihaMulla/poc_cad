import { useCallback, useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api } from '../api'
import { Alert, Button, NotInPoc, Spinner, useAction, useLoad } from '../components/ui'
import { ViewerCanvas, useCaseScans } from '../viewer/ViewerCanvas'
import type { ViewerEngine } from '../viewer/ViewerEngine'
import { DentistFeedback, StatusTracker } from '../workspace/RightPanel'
import '../workspace/workspace.css'

/** S11 Dentist review via an authorized case link (stub backend: GET /review/{token} seeded, writes 501). */
export function DentistReviewPage() {
  const { token = 'demo' } = useParams()
  const act = useAction()
  const review = useLoad(() => api.getReview(token), [token])
  const kase = useLoad(() => (review.data ? api.getCase(review.data.case_id) : Promise.resolve(undefined)), [review.data?.case_id])
  const { scans, error } = useCaseScans(kase.data)
  const engine = useRef<ViewerEngine | null>(null)
  const [ready, setReady] = useState(false)
  const [comment, setComment] = useState('')
  const onReady = useCallback((e: ViewerEngine) => { engine.current = e; e.setInteraction('select'); e.onPick = () => {}; setReady(true) }, [])
  useEffect(() => {
    if (!ready || !scans) return
    engine.current!.setScans(scans.map(s => ({ id: s.scanId, jaw: s.jaw, geometry: s.geometry, labels: s.labels, excluded: s.excluded })))
    engine.current!.setTarget(kase.data?.target_fdi ?? null)
  }, [ready, scans, kase.data])
  const r = review.data
  return (
    <div className="workspace">
      <aside className="ws-left">
        <div className="review-card">
          <h3>Dentist review</h3>
          <p className="caption" style={{ margin: '0 0 8px' }}>Authorized link – this case only.</p>
          <Button variant="primary" onClick={() => act(() => api.approveReview(token), 'Approval recorded.')}>Approve design</Button>
          <label className="field"><span className="field-label">Comment</span>
            <textarea value={comment} onChange={e => setComment(e.target.value)} aria-label="Comment" /></label>
          <Button onClick={() => act(() => api.commentReview(token, comment), 'Comment sent.')} style={{ marginTop: 12 }} disabled={!comment.trim()}>Send comment</Button>
        </div>
        <div style={{ marginTop: 14 }}><NotInPoc>The dentist link is not part of the POC: the case is shown read-only and approval/comments call stub endpoints.</NotInPoc></div>
      </aside>
      <section className="ws-center">
        <ViewerCanvas onReady={onReady} />
        <div className="ws-top" style={{ top: 67 }}>{kase.data && <StatusTracker status={kase.data.status} />}</div>
        {(review.error || error || !scans) && (
          <div className="viewer-msg">{review.error ? <Alert kind="red">{review.error.message}</Alert> : error ? <Alert kind="red">{error}</Alert> : <Spinner label="Loading case…" />}</div>
        )}
        <div className="selected-chip">Selected tooth: FDI <b>{r?.target_fdi ?? '—'}</b></div>
      </section>
      <aside className="ws-right"><DentistFeedback status={r?.status} comments={r?.comments} /></aside>
    </div>
  )
}

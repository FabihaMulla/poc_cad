import { useEffect, useRef, useState } from 'react'
import * as THREE from 'three'
import { ViewerEngine } from './ViewerEngine'
import { api } from '../api'
import { decodeF16, loadMesh } from './meshLoader'
import type { Case, Jaw, Segmentation } from '../types/api'

/** React wrapper: owns the canvas, hands the engine to the parent once. */
export function ViewerCanvas({ onReady }: { onReady: (e: ViewerEngine) => void }) {
  const host = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const e = new ViewerEngine(host.current!)
    onReady(e)
    ;(window as unknown as { __viewer?: ViewerEngine }).__viewer = e // for Playwright checks
    return () => e.dispose()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])
  return <div className="viewer-canvas" ref={host} />
}

export interface LoadedScan {
  scanId: string
  jaw: Jaw
  geometry: THREE.BufferGeometry
  seg: Segmentation | null
  labels: Uint8Array | null
  labelsRaw: Uint8Array | null
  confidence: Float32Array | null
  excluded: Uint8Array | null
}

async function bin(url: string) {
  const r = await fetch(url, { credentials: 'include' })
  if (!r.ok) throw new Error(`Could not load ${url} (${r.status})`)
  return r.arrayBuffer()
}

/** numpy packbits(bitorder="little") → one byte per face (as built: excluded.bitmask). */
export function unpackBits(buf: ArrayBuffer, n: number): Uint8Array {
  const b = new Uint8Array(buf)
  if (b.length === n) return b // already one byte per face
  const out = new Uint8Array(n)
  for (let i = 0; i < n; i++) out[i] = (b[i >> 3] >> (i & 7)) & 1
  return out
}

/**
 * Loads every scan of a case: mesh, and, once segmentation has succeeded, labels / raw labels /
 * confidence / excluded faces. While segmentation runs only the plain mesh is shown.
 */
export function useCaseScans(kase: Case | undefined) {
  const [scans, setScans] = useState<LoadedScan[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const ready = !!kase && !['queued', 'processing'].includes(kase.status) && !(kase.status === 'failed' && kase.jobs.segmentation?.status === 'failed')
  const key = kase ? `${kase.case_id}:${ready}:${kase.scans.map(s => s.scan_id).join(',')}` : ''
  useEffect(() => {
    if (!kase) return
    let alive = true
    setError(null)
    Promise.all(kase.scans.map(async s => {
      let seg: Segmentation | null = null
      if (ready) seg = await api.getSegmentation(kase.case_id, s.scan_id).catch(() => null)
      const url = seg?.urls.mesh ?? s.download_url
      if (!url) throw new Error(`No download link for the ${s.jaw} scan yet.`)
      const geometry = (await loadMesh(url, s.format)).clone()
      const n = geometry.getAttribute('position').count / 3
      let labels: Uint8Array | null = null, labelsRaw: Uint8Array | null = null, confidence: Float32Array | null = null, excluded: Uint8Array | null = null
      if (seg) {
        const [l, lr, c, ex] = await Promise.all([bin(seg.urls.labels), bin(seg.urls.labels_raw).catch(() => null), bin(seg.urls.confidence).catch(() => null), bin(seg.urls.excluded).catch(() => null)])
        labels = new Uint8Array(l)
        if (labels.length !== n) throw new Error(`Label count (${labels.length}) does not match the ${s.jaw} mesh (${n} faces).`)
        labelsRaw = lr ? new Uint8Array(lr) : null
        confidence = c ? decodeF16(c) : null
        excluded = ex ? unpackBits(ex, n) : null
      }
      return { scanId: s.scan_id, jaw: s.jaw, geometry, seg, labels, labelsRaw, confidence, excluded }
    }))
      .then(r => alive && setScans(r))
      .catch(e => alive && setError(e instanceof Error ? e.message : String(e)))
    return () => { alive = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key])
  return { scans, error }
}

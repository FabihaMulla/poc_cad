/**
 * MOCK ONLY. Cheap geometric stand-ins so the screens can be exercised before the backend exists.
 * Nothing here is the DilatedToothSegNet model or the analysis methods of ANALYSIS_METHODS.md;
 * every result made from it is flagged `mock: true` and the UI says so.
 */
import type { Jaw, Vec3 } from '../../types/api'

export interface MockSeg { labels: Uint8Array; confidence: Float32Array; occlusal: Vec3; front: Vec3 }

// Typical mesio-distal widths (mm), central incisor → second molar; used to split the arch.
const WIDTHS = [8.5, 6.5, 7.5, 7, 7, 10, 9.5]

/** Face centroids of a non-indexed position array. */
export function centroids(pos: Float32Array): Float32Array {
  const n = pos.length / 9, c = new Float32Array(n * 3)
  for (let f = 0; f < n; f++) for (let k = 0; k < 3; k++) c[f * 3 + k] = (pos[f * 9 + k] + pos[f * 9 + 3 + k] + pos[f * 9 + 6 + k]) / 3
  return c
}

export function mockSegment(pos: Float32Array, jaw: Jaw): MockSeg {
  const c = centroids(pos), n = c.length / 3
  const sign = jaw === 'lower' ? 1 : -1 // Teeth3DS-style frames: crowns point +z (lower) / -z (upper)
  let xmin = Infinity, xmax = -Infinity, ymin = Infinity, ymax = -Infinity, hmin = Infinity, hmax = -Infinity
  for (let f = 0; f < n; f++) {
    const x = c[f * 3], y = c[f * 3 + 1], h = sign * c[f * 3 + 2]
    xmin = Math.min(xmin, x); xmax = Math.max(xmax, x); ymin = Math.min(ymin, y); ymax = Math.max(ymax, y)
    hmin = Math.min(hmin, h); hmax = Math.max(hmax, h)
  }
  const cx = (xmin + xmax) / 2, w = xmax - xmin
  // Front of the arch: the side where the central strip reaches the bounding-box edge (incisors).
  let stripMin = Infinity, stripMax = -Infinity
  for (let f = 0; f < n; f++) if (Math.abs(c[f * 3] - cx) < 0.08 * w && sign * c[f * 3 + 2] > hmin + 0.5 * (hmax - hmin)) {
    stripMin = Math.min(stripMin, c[f * 3 + 1]); stripMax = Math.max(stripMax, c[f * 3 + 1])
  }
  const s = ymax - stripMax < stripMin - ymin ? 1 : -1
  const yBack = s === 1 ? ymin : ymax
  const thr = hmin + 0.56 * (hmax - hmin)
  const theta = new Float32Array(n)
  const thetas: number[] = []
  for (let f = 0; f < n; f++) {
    theta[f] = Math.atan2(c[f * 3] - cx, s * (c[f * 3 + 1] - yBack) + 1e-6)
    if (sign * c[f * 3 + 2] > thr) thetas.push(Math.abs(theta[f]))
  }
  thetas.sort((a, b) => a - b)
  const tmax = thetas[Math.floor(thetas.length * 0.995)] ?? 1.5
  const total = WIDTHS.reduce((a, b) => a + b, 0)
  const bounds: number[] = []
  WIDTHS.reduce((acc, wd) => (bounds.push((acc + wd) / total), acc + wd), 0)
  const labels = new Uint8Array(n), confidence = new Float32Array(n)
  for (let f = 0; f < n; f++) {
    const h = sign * c[f * 3 + 2]
    if (h <= thr) { labels[f] = 0; confidence[f] = 0.97; continue }
    const u = Math.min(0.9999, Math.abs(theta[f]) / tmax)
    const k = bounds.findIndex(b => u < b) // 0 = central incisor … 6 = second molar
    labels[f] = theta[f] >= 0 ? 8 - k : 9 + k
    confidence[f] = 0.78 + 0.2 * (((labels[f] * 37) % 11) / 10) - (Math.abs(h - thr) < 0.6 ? 0.25 : 0)
  }
  return { labels, confidence, occlusal: [0, 0, sign], front: [0, s, 0] }
}

/** Welds a non-indexed mesh: returns per-corner vertex ids. */
export function weld(pos: Float32Array): { ids: Uint32Array; verts: Float32Array } {
  const map = new Map<string, number>(), ids = new Uint32Array(pos.length / 3), verts: number[] = []
  for (let i = 0; i < ids.length; i++) {
    const key = `${Math.round(pos[i * 3] * 1e4)},${Math.round(pos[i * 3 + 1] * 1e4)},${Math.round(pos[i * 3 + 2] * 1e4)}`
    let id = map.get(key)
    if (id === undefined) { id = verts.length / 3; map.set(key, id); verts.push(pos[i * 3], pos[i * 3 + 1], pos[i * 3 + 2]) }
    ids[i] = id
  }
  return { ids, verts: new Float32Array(verts) }
}

/** Longest closed (or open) chain of edges separating faces with `inside(f)` from the rest. */
export function boundaryLoop(pos: Float32Array, inside: (f: number) => boolean, outsideOk: (f: number) => boolean = () => true): Vec3[] {
  const { ids, verts } = weld(pos)
  const nF = ids.length / 3
  const edgeFaces = new Map<number, number[]>()
  const key = (a: number, b: number) => (a < b ? a * 4194304 + b : b * 4194304 + a)
  for (let f = 0; f < nF; f++) for (let e = 0; e < 3; e++) {
    const k = key(ids[f * 3 + e], ids[f * 3 + ((e + 1) % 3)])
    const l = edgeFaces.get(k); if (l) l.push(f); else edgeFaces.set(k, [f])
  }
  const adj = new Map<number, number[]>()
  edgeFaces.forEach((fs, k) => {
    if (fs.length !== 2) return
    const [a, b] = fs, ia = inside(a), ib = inside(b)
    if (ia === ib) return
    if (!outsideOk(ia ? b : a)) return
    const v1 = Math.floor(k / 4194304), v2 = k % 4194304
    ;(adj.get(v1) ?? adj.set(v1, []).get(v1)!).push(v2)
    ;(adj.get(v2) ?? adj.set(v2, []).get(v2)!).push(v1)
  })
  const seen = new Set<number>()
  let best: number[] = []
  adj.forEach((_, start) => {
    if (seen.has(start)) return
    const chain = [start]; seen.add(start)
    let cur = start
    for (;;) {
      const nxt = (adj.get(cur) ?? []).find(v => !seen.has(v))
      if (nxt === undefined) break
      chain.push(nxt); seen.add(nxt); cur = nxt
    }
    if (chain.length > best.length) best = chain
  })
  return best.map(v => [verts[v * 3], verts[v * 3 + 1], verts[v * 3 + 2]] as Vec3)
}

export function smoothLoop(pts: Vec3[], iters = 6): Vec3[] {
  let p = pts
  for (let it = 0; it < iters; it++) p = p.map((_, i) => {
    const a = p[(i - 1 + p.length) % p.length], b = p[i], c = p[(i + 1) % p.length]
    return [(a[0] + 2 * b[0] + c[0]) / 4, (a[1] + 2 * b[1] + c[1]) / 4, (a[2] + 2 * b[2] + c[2]) / 4] as Vec3
  })
  return p
}

export function loopLength(p: Vec3[], closed = true): number {
  let L = 0
  for (let i = 0; i < p.length - (closed ? 0 : 1); i++) L += dist(p[i], p[(i + 1) % p.length])
  return L
}

export function resample(p: Vec3[], count: number): Vec3[] {
  if (p.length < 2) return p
  const L = loopLength(p), step = L / count, out: Vec3[] = []
  let acc = 0, i = 0, a = p[0], b = p[1 % p.length]
  out.push([...a] as Vec3)
  let need = step
  while (out.length < count && i < p.length) {
    const seg = dist(a, b)
    if (acc + seg >= need) {
      const t = (need - acc) / seg
      out.push([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t])
      need += step
    } else { acc += seg; i++; a = p[i % p.length]; b = p[(i + 1) % p.length] }
  }
  return out
}

/** Closed centripetal Catmull-Rom through control points. */
export function catmullRomClosed(cp: Vec3[], perSeg = 10): Vec3[] {
  const out: Vec3[] = [], n = cp.length
  for (let i = 0; i < n; i++) {
    const p0 = cp[(i - 1 + n) % n], p1 = cp[i], p2 = cp[(i + 1) % n], p3 = cp[(i + 2) % n]
    for (let s = 0; s < perSeg; s++) {
      const t = s / perSeg, t2 = t * t, t3 = t2 * t
      out.push([0, 1, 2].map(k => 0.5 * (2 * p1[k] + (-p0[k] + p2[k]) * t + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2 + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3)) as Vec3)
    }
  }
  return out
}

export const dist = (a: Vec3, b: Vec3) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2])

/** Minimum distance between two point sets (subsampled brute force), with the midpoint of the closest pair. */
export function minDistance(a: Vec3[], b: Vec3[], cap = 2500): { d: number; at: Vec3 } {
  const sa = subsample(a, cap), sb = subsample(b, cap)
  let best = Infinity, at: Vec3 = [0, 0, 0]
  for (const p of sa) for (const q of sb) {
    const d = (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2
    if (d < best) { best = d; at = [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2, (p[2] + q[2]) / 2] }
  }
  return { d: Math.sqrt(best), at }
}

function subsample<T>(a: T[], cap: number): T[] {
  if (a.length <= cap) return a
  const step = a.length / cap
  return Array.from({ length: cap }, (_, i) => a[Math.floor(i * step)])
}

export function facePoints(pos: Float32Array, sel: (f: number) => boolean): Vec3[] {
  const out: Vec3[] = []
  for (let f = 0; f < pos.length / 9; f++) if (sel(f)) out.push([pos[f * 9], pos[f * 9 + 1], pos[f * 9 + 2]])
  return out
}

export function faceNormalArea(pos: Float32Array, f: number): { n: Vec3; area: number } {
  const o = f * 9
  const ux = pos[o + 3] - pos[o], uy = pos[o + 4] - pos[o + 1], uz = pos[o + 5] - pos[o + 2]
  const vx = pos[o + 6] - pos[o], vy = pos[o + 7] - pos[o + 1], vz = pos[o + 8] - pos[o + 2]
  const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx
  const len = Math.hypot(nx, ny, nz) || 1
  return { n: [nx / len, ny / len, nz / len], area: len / 2 }
}

import * as THREE from 'three'
import { STLLoader } from 'three/examples/jsm/loaders/STLLoader.js'
import { PLYLoader } from 'three/examples/jsm/loaders/PLYLoader.js'
import { OBJLoader } from 'three/examples/jsm/loaders/OBJLoader.js'

/**
 * Loads a scan into a NON-indexed BufferGeometry so that face i of the file is triangle i here
 * (positions 9i..9i+8). Labels from the API are per original face, in file order (API note in README).
 */
const cache = new Map<string, Promise<THREE.BufferGeometry>>()

export function formatOf(url: string, hint?: string): 'stl' | 'ply' | 'obj' {
  const h = (hint ?? url.split('?')[0].split('.').pop() ?? '').toLowerCase()
  return h === 'ply' ? 'ply' : h === 'obj' ? 'obj' : 'stl'
}

export function loadMesh(url: string, format?: string): Promise<THREE.BufferGeometry> {
  const key = url
  let p = cache.get(key)
  if (!p) {
    p = fetch(url, { credentials: 'include' })
      .then(r => {
        if (!r.ok) throw new Error(`Could not load scan (${r.status})`)
        return r.arrayBuffer()
      })
      .then(buf => parseMesh(buf, formatOf(url, format)))
    p.catch(() => cache.delete(key))
    cache.set(key, p)
  }
  return p
}

export function parseMesh(buf: ArrayBuffer, format: 'stl' | 'ply' | 'obj'): THREE.BufferGeometry {
  let g: THREE.BufferGeometry
  if (format === 'ply') g = new PLYLoader().parse(buf)
  else if (format === 'obj') {
    const grp = new OBJLoader().parse(new TextDecoder().decode(buf))
    const mesh = grp.children.find(c => (c as THREE.Mesh).isMesh) as THREE.Mesh | undefined
    if (!mesh) throw new Error('OBJ file has no mesh')
    g = mesh.geometry
  } else g = new STLLoader().parse(buf)
  if (g.index) g = g.toNonIndexed()
  // Keep only positions; normals recomputed per face for flat, scanner-like shading.
  const out = new THREE.BufferGeometry()
  out.setAttribute('position', g.getAttribute('position'))
  out.computeVertexNormals()
  out.computeBoundingBox()
  out.computeBoundingSphere()
  return out
}

/** Decode IEEE half floats (confidence.f16) without relying on Float16Array. */
export function decodeF16(buf: ArrayBuffer): Float32Array {
  const u = new Uint16Array(buf)
  const out = new Float32Array(u.length)
  for (let i = 0; i < u.length; i++) {
    const h = u[i], s = h & 0x8000 ? -1 : 1, e = (h >> 10) & 0x1f, f = h & 0x3ff
    out[i] = e === 0 ? s * 2 ** -14 * (f / 1024) : e === 31 ? (f ? NaN : s * Infinity) : s * 2 ** (e - 15) * (1 + f / 1024)
  }
  return out
}

// MOCK ONLY: client-side file writers used by the mock export endpoint.

export function stlBinary(pos: Float32Array, faces: number[], header = 'Dental CAD POC mock export'): Blob {
  const buf = new ArrayBuffer(84 + faces.length * 50), dv = new DataView(buf)
  const h = new TextEncoder().encode(header.slice(0, 79))
  new Uint8Array(buf, 0, 80).set(h)
  dv.setUint32(80, faces.length, true)
  let o = 84
  for (const f of faces) {
    const p = f * 9
    const ux = pos[p + 3] - pos[p], uy = pos[p + 4] - pos[p + 1], uz = pos[p + 5] - pos[p + 2]
    const vx = pos[p + 6] - pos[p], vy = pos[p + 7] - pos[p + 1], vz = pos[p + 8] - pos[p + 2]
    let nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx
    const l = Math.hypot(nx, ny, nz) || 1; nx /= l; ny /= l; nz /= l
    dv.setFloat32(o, nx, true); dv.setFloat32(o + 4, ny, true); dv.setFloat32(o + 8, nz, true)
    for (let k = 0; k < 9; k++) dv.setFloat32(o + 12 + k * 4, pos[p + k], true)
    dv.setUint16(o + 48, 0, true)
    o += 50
  }
  return new Blob([buf], { type: 'model/stl' })
}

/** Binary PLY, one vertex per corner (no welding), face property `label` (uchar). */
export function plyLabelled(pos: Float32Array, labels: Uint8Array): Blob {
  const nF = labels.length
  const header = `ply\nformat binary_little_endian 1.0\ncomment Dental CAD POC mock export, labels = model classes 0..16\nelement vertex ${nF * 3}\nproperty float x\nproperty float y\nproperty float z\nelement face ${nF}\nproperty list uchar int vertex_indices\nproperty uchar label\nend_header\n`
  const hb = new TextEncoder().encode(header)
  const buf = new ArrayBuffer(hb.length + nF * 36 + nF * 14), dv = new DataView(buf)
  new Uint8Array(buf).set(hb)
  let o = hb.length
  for (let i = 0; i < nF * 9; i++) { dv.setFloat32(o, pos[i], true); o += 4 }
  for (let f = 0; f < nF; f++) {
    dv.setUint8(o, 3); dv.setInt32(o + 1, f * 3, true); dv.setInt32(o + 5, f * 3 + 1, true); dv.setInt32(o + 9, f * 3 + 2, true)
    dv.setUint8(o + 13, labels[f]); o += 14
  }
  return new Blob([buf], { type: 'application/octet-stream' })
}

const CRC = (() => {
  const t = new Uint32Array(256)
  for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0 }
  return t
})()
function crc32(d: Uint8Array) { let c = 0xffffffff; for (let i = 0; i < d.length; i++) c = CRC[(c ^ d[i]) & 0xff] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0 }

/** Minimal store-only ZIP writer. */
export async function zip(entries: { name: string; blob: Blob }[]): Promise<Blob> {
  const parts: BlobPart[] = [], central: BlobPart[] = []
  let offset = 0, cLen = 0
  for (const e of entries) {
    const data = new Uint8Array(await e.blob.arrayBuffer()), name = new Uint8Array(new TextEncoder().encode(e.name)), crc = crc32(data)
    const lh = new DataView(new ArrayBuffer(30))
    lh.setUint32(0, 0x04034b50, true); lh.setUint16(4, 20, true); lh.setUint32(14, crc, true)
    lh.setUint32(18, data.length, true); lh.setUint32(22, data.length, true); lh.setUint16(26, name.length, true)
    parts.push(lh.buffer, name, data)
    const ch = new DataView(new ArrayBuffer(46))
    ch.setUint32(0, 0x02014b50, true); ch.setUint16(4, 20, true); ch.setUint16(6, 20, true); ch.setUint32(16, crc, true)
    ch.setUint32(20, data.length, true); ch.setUint32(24, data.length, true); ch.setUint16(28, name.length, true); ch.setUint32(42, offset, true)
    const c = new Uint8Array(46 + name.length); c.set(new Uint8Array(ch.buffer)); c.set(name, 46); central.push(c); cLen += c.length
    offset += 30 + name.length + data.length
  }
  const size = cLen
  const end = new DataView(new ArrayBuffer(22))
  end.setUint32(0, 0x06054b50, true); end.setUint16(8, entries.length, true); end.setUint16(10, entries.length, true)
  end.setUint32(12, size, true); end.setUint32(16, offset, true)
  return new Blob([...parts, ...central, end.buffer], { type: 'application/zip' })
}

export function encodeF16(a: Float32Array): Uint16Array {
  const out = new Uint16Array(a.length), f32 = new Float32Array(1), u32 = new Uint32Array(f32.buffer)
  for (let i = 0; i < a.length; i++) {
    f32[0] = a[i]; const x = u32[0]
    const s = (x >>> 16) & 0x8000, e = ((x >>> 23) & 0xff) - 127 + 15, m = x & 0x7fffff
    out[i] = e <= 0 ? s : e >= 31 ? s | 0x7c00 : s | (e << 10) | (m >>> 13)
  }
  return out
}

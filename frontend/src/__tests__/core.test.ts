import { describe, expect, it } from 'vitest'
import { classToFdi, fdiToClass, jawFromFileName, jawOfFdi, neighbours } from '../lib/fdi'
import { decodeF16 } from '../viewer/meshLoader'
import { encodeF16, stlBinary, zip } from '../api/mock/files'
import { catmullRomClosed, loopLength, resample } from '../api/mock/geometry'
import { normaliseAnalysis } from '../api/http'
import { unpackBits } from '../viewer/ViewerCanvas'
import { relTime } from '../components/ui'
import type { Vec3 } from '../types/api'

describe('FDI mapping (mirror of ai_engine/dental_ai/fdi.py)', () => {
  it('maps classes like the engine', () => {
    expect(classToFdi(1, 'upper')).toBe(18)
    expect(classToFdi(8, 'upper')).toBe(11)
    expect(classToFdi(9, 'upper')).toBe(21)
    expect(classToFdi(16, 'lower')).toBe(48)
    expect(classToFdi(3, 'lower')).toBe(36)
  })
  it('round-trips every tooth', () => {
    for (const jaw of ['upper', 'lower'] as const) for (let c = 1; c <= 16; c++) expect(fdiToClass(classToFdi(c, jaw), jaw)).toBe(c)
  })
  it('knows jaws and neighbours', () => {
    expect(jawOfFdi(36)).toBe('lower')
    expect(neighbours(36)).toEqual({ mesial: 35, distal: 37 })
    expect(neighbours(11)).toEqual({ mesial: 21, distal: 12 })
    expect(neighbours(48).distal).toBeNull()
  })
  it('guesses the jaw from a file name', () => {
    expect(jawFromFileName('upper.stl')).toBe('upper')
    expect(jawFromFileName('Patient_Mandible.ply')).toBe('lower')
    expect(jawFromFileName('scan01.stl')).toBeNull()
  })
})

describe('binary helpers', () => {
  it('float16 encode/decode round-trips confidences', () => {
    const a = new Float32Array([0, 0.5, 0.88, 1, 0.123])
    const back = decodeF16(encodeF16(a).buffer as ArrayBuffer)
    a.forEach((v, i) => expect(back[i]).toBeCloseTo(v, 2))
  })
  it('unpacks numpy packbits(bitorder="little")', () => {
    const packed = new Uint8Array([0b00000101, 0b1]).buffer
    expect([...unpackBits(packed, 9)]).toEqual([1, 0, 1, 0, 0, 0, 0, 0, 1])
  })
  it('writes a valid binary STL', async () => {
    const pos = new Float32Array([0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 1, 0, 1, 0, 1, 1])
    const b = new Uint8Array(await stlBinary(pos, [1]).arrayBuffer())
    const dv = new DataView(b.buffer)
    expect(b.length).toBe(84 + 50)
    expect(dv.getUint32(80, true)).toBe(1)
    expect(dv.getFloat32(84 + 12, true)).toBe(0) // first vertex of face 1
    expect(dv.getFloat32(84 + 12 + 8, true)).toBe(1)
  })
  it('writes a zip with a central directory', async () => {
    const z = new Uint8Array(await (await zip([{ name: 'a.txt', blob: new Blob(['hello']) }])).arrayBuffer())
    expect(new DataView(z.buffer).getUint32(0, true)).toBe(0x04034b50)
    expect(new DataView(z.buffer).getUint32(z.length - 22, true)).toBe(0x06054b50)
  })
})

describe('margin geometry (mock)', () => {
  const circle: Vec3[] = Array.from({ length: 200 }, (_, i) => [5 * Math.cos(i / 200 * 2 * Math.PI), 5 * Math.sin(i / 200 * 2 * Math.PI), 0])
  it('resamples a loop evenly', () => {
    const r = resample(circle, 16)
    expect(r).toHaveLength(16)
    expect(loopLength(r)).toBeCloseTo(2 * Math.PI * 5, 0)
  })
  it('closed Catmull-Rom passes through control points', () => {
    const cp = resample(circle, 8)
    const s = catmullRomClosed(cp, 10)
    expect(s).toHaveLength(80)
    expect(s[10][0]).toBeCloseTo(cp[1][0], 6)
  })
})

describe('API adapters', () => {
  it('flattens the as-built analysis shape', () => {
    const a = normaliseAnalysis({ margin: { job: { job_id: 'j', type: 'margin', status: 'succeeded' }, result: { status: 'measured', values: {} } }, contacts: null })
    expect(a.jobs?.margin?.job_id).toBe('j')
    expect(a.margin?.status).toBe('measured')
    expect(a.contacts).toBeUndefined()
  })
  it('formats relative times like the prototype', () => {
    const now = Date.parse('2026-12-09T12:00:00Z')
    expect(relTime('2026-12-09T11:59:50Z', now)).toBe('just now')
    expect(relTime('2026-12-09T11:58:00Z', now)).toBe('2 min ago')
    expect(relTime('2026-12-09T11:00:00Z', now)).toBe('1 h ago')
  })
})

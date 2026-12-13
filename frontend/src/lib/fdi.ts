// Mirror of ai_engine/dental_ai/fdi.py (fixed mapping, do not change).
import type { Jaw } from '../types/api'

export function classToFdi(c: number, jaw: Jaw): number {
  if (c < 1 || c > 16) throw new Error('class must be 1..16')
  const q = jaw === 'upper' ? (c <= 8 ? 1 : 2) : c <= 8 ? 3 : 4
  return q * 10 + (c <= 8 ? 9 - c : c - 8)
}

export function fdiToClass(fdi: number, jaw: Jaw): number {
  for (let c = 1; c <= 16; c++) if (classToFdi(c, jaw) === fdi) return c
  throw new Error(`FDI ${fdi} is not a tooth of the ${jaw} jaw`)
}

export function jawOfFdi(fdi: number): Jaw {
  const q = Math.floor(fdi / 10)
  if (q === 1 || q === 2) return 'upper'
  if (q === 3 || q === 4) return 'lower'
  throw new Error(`not a permanent-tooth FDI number: ${fdi}`)
}

export function neighbours(fdi: number): { mesial: number; distal: number | null } {
  const q = Math.floor(fdi / 10), n = fdi % 10
  const mesial = n > 1 ? q * 10 + n - 1 : ({ 1: 21, 2: 11, 3: 41, 4: 31 } as Record<number, number>)[q]
  return { mesial, distal: n < 8 ? q * 10 + n + 1 : null }
}

export const ALL_FDI: number[] = [1, 2, 3, 4].flatMap(q => [1, 2, 3, 4, 5, 6, 7, 8].map(n => q * 10 + n))

/** Guess the jaw from a file name ("upper.stl", "mandible_scan.ply"…). Null when unclear. */
export function jawFromFileName(name: string): Jaw | null {
  const n = name.toLowerCase()
  if (/(upper|maxill|oben|\bup\b|_u\.|-u\.)/.test(n)) return 'upper'
  if (/(lower|mandib|unten|\blow\b|_l\.|-l\.)/.test(n)) return 'lower'
  return null
}

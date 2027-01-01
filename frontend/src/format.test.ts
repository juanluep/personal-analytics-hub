import { describe, expect, it } from 'vitest'
import {
  formatDay,
  formatNumber,
  formatQuality,
  formatSeconds,
  formatTime,
  formatTriState,
} from './format'

describe('Formateadores es-ES', () => {
  it('formatDay muestra fecha civil sin desfase de zona', () => {
    expect(formatDay('2026-12-31')).toContain('31')
    expect(formatDay('2026-12-31')).not.toContain('30')
  })

  it('formatNumber deja la ausencia como guion, nunca cero', () => {
    expect(formatNumber(null)).toBe('—')
    expect(formatNumber(12.8, 2, 'kWh')).toBe('12,80 kWh')
  })

  it('formatSeconds combina horas y minutos', () => {
    expect(formatSeconds(null)).toBe('—')
    expect(formatSeconds(3600)).toBe('1 h 00 min')
    expect(formatSeconds(150)).toBe('2 min')
  })

  it('formatQuality traduce los marcadores', () => {
    expect(formatQuality(['derived', 'partial'])).toBe('derivado · parcial')
    expect(formatQuality(['missing'])).toBe('sin datos')
  })

  it('formatTriState distingue desconocido de no', () => {
    expect(formatTriState(null)).toBe('desconocido')
    expect(formatTriState(false)).toBe('no')
    expect(formatTriState(true)).toBe('sí')
  })

  it('formatTime formatea instantes locales', () => {
    expect(formatTime('2026-12-31T12:44:00+01:00')).toBe('12:44')
  })
})

import { describe, it, expect } from 'vitest'
import { dateInRange, deviates, intervalDays, toLocalInput } from '../deliveryQuestion'

const q = { from_at: '2026-10-07T09:01:00Z', to_at: '2026-10-22T20:49:00Z' }

describe('deliveryQuestion helpers (spec 018)', () => {
  it('counts the days of the interval', () => {
    expect(intervalDays(q)).toBe(15)
  })
  it('accepts dates inside the interval only', () => {
    expect(dateInRange('2026-10-22T07:30:00Z', q)).toBe(true)
    expect(dateInRange('2026-10-22T20:49:00Z', q)).toBe(true)
    expect(dateInRange('2026-10-07T09:01:00Z', q)).toBe(false)
    expect(dateInRange('2026-10-23T00:00:00Z', q)).toBe(false)
    expect(dateInRange('nonsense', q)).toBe(false)
  })
  it('uses the server tolerance max(20 l, 2 %)', () => {
    expect(deviates(800, 862)).toBe(true)
    expect(deviates(842, 862)).toBe(false)
    expect(deviates(3000, 2950)).toBe(false)
  })
  it('formats a local datetime input value', () => {
    expect(toLocalInput('2026-10-22T20:49:00Z')).toMatch(/^2026-10-2\dT\d\d:49$/)
  })
})

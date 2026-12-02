/** Helpers for the delivery question after saving an oil reading (spec 018). */

export interface DeliveryQuestion {
  meter_id: string
  property_id: string
  from_reading_id: number
  to_reading_id: number
  from_at: string
  to_at: string
  rise: number
  estimated_consumption: number | null
  rate_basis: string | null
  suggested_liters: number
  can_record: boolean
}

/** Whole days of the interval (rounded), for the explanation. */
export function intervalDays(q: Pick<DeliveryQuestion, 'from_at' | 'to_at'>): number {
  return Math.round((new Date(q.to_at).getTime() - new Date(q.from_at).getTime()) / 86_400_000)
}

/** The delivery must lie after the earlier reading and not after the later one. */
export function dateInRange(iso: string, q: Pick<DeliveryQuestion, 'from_at' | 'to_at'>): boolean {
  const t = new Date(iso).getTime()
  if (Number.isNaN(t)) return false
  return t > new Date(q.from_at).getTime() && t <= new Date(q.to_at).getTime()
}

/** Same tolerance as the server (max(20 l, 2 %)); only a hint, the server decides the marks. */
export function deviates(liters: number, expected: number): boolean {
  return Math.abs(liters - expected) > Math.max(20, 0.02 * liters)
}

/** ISO instant -> value for <input type="datetime-local"> in local time. */
export function toLocalInput(iso: string): string {
  const d = new Date(iso)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

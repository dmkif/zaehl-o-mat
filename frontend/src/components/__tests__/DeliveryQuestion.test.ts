import { describe, expect, it, vi, beforeEach } from 'vitest'
import { createApp, nextTick } from 'vue'
import { createPinia } from 'pinia'
import { createI18n } from 'vue-i18n'
import de from '@/locales/de'

const apiFetch = vi.fn()
vi.mock('@/utils/api', () => ({ apiFetch: (...a: unknown[]) => apiFetch(...a) }))

import DeliveryQuestion from '../DeliveryQuestion.vue'

const question = {
  meter_id: 'm', property_id: 'p', from_reading_id: 48, to_reading_id: 62,
  from_at: '2026-10-07T09:01:00Z', to_at: '2026-10-22T20:49:00Z',
  rise: 816, estimated_consumption: 55, rate_basis: '30d', suggested_liters: 871, can_record: true,
}

async function mount(q = question) {
  const el = document.createElement('div')
  document.body.appendChild(el)
  const events: string[] = []
  const app = createApp(DeliveryQuestion, { question: q, onClose: () => events.push('close'), onDone: () => events.push('done') })
  app.use(createPinia())
  app.use(createI18n({ legacy: false, locale: 'de', messages: { de } }))
  app.mount(el)
  await nextTick()
  return { el, events }
}

describe('DeliveryQuestion (spec 018)', () => {
  beforeEach(() => apiFetch.mockReset())

  it('prefills the suggestion and explains it', async () => {
    const { el } = await mount()
    expect((el.querySelector('[data-testid=liters]') as HTMLInputElement).value).toBe('871')
    expect(el.querySelector('[data-testid=explain]')!.textContent).toContain('816 l + ca. 55 l Verbrauch in 15 Tagen = 871 l')
  })

  it('records the delivery with the edited values', async () => {
    apiFetch.mockResolvedValue({ ok: true, json: async () => ({}) })
    const { el, events } = await mount()
    el.querySelector<HTMLButtonElement>('[data-testid=record]')!.click()
    await new Promise((r) => setTimeout(r, 0))
    const [url, init] = apiFetch.mock.calls[0]
    expect(url).toBe('/api/properties/p/oil-deliveries/')
    const body = JSON.parse((init as RequestInit).body as string)
    expect(body.liters).toBe(871)
    expect(events).toContain('done')
  })

  it('dismisses as reading error', async () => {
    apiFetch.mockResolvedValue({ ok: true, json: async () => ({}) })
    const { el } = await mount()
    el.querySelector<HTMLButtonElement>('[data-testid=reading-error]')!.click()
    await new Promise((r) => setTimeout(r, 0))
    expect(apiFetch.mock.calls[0][0]).toBe('/api/properties/p/oil-deliveries/probable/dismiss')
    expect(JSON.parse(apiFetch.mock.calls[0][1].body)).toEqual({ from_reading_id: 48, to_reading_id: 62 })
  })

  it('warns when the amount does not fit the readings', async () => {
    const { el } = await mount()
    const input = el.querySelector('[data-testid=liters]') as HTMLInputElement
    input.value = '800'
    input.dispatchEvent(new Event('input'))
    await nextTick()
    expect(el.querySelector('[data-testid=deviation]')).not.toBeNull()
  })

  it('later closes without a request', async () => {
    const { el, events } = await mount()
    el.querySelector<HTMLButtonElement>('[data-testid=later]')!.click()
    expect(events).toEqual(['close'])
    expect(apiFetch).not.toHaveBeenCalled()
  })

  it('without delivery rights shows only the note', async () => {
    const { el } = await mount({ ...question, can_record: false })
    expect(el.querySelector('[data-testid=no-rights]')).not.toBeNull()
    expect(el.querySelector('[data-testid=record]')).toBeNull()
    expect(el.querySelector('[data-testid=reading-error]')).toBeNull()
  })
})

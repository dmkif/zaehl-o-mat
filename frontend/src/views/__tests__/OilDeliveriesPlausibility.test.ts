import { describe, expect, it, vi, beforeEach } from 'vitest'
import { createApp, defineComponent, h } from 'vue'
import { createPinia } from 'pinia'
import { createI18n } from 'vue-i18n'
import de from '@/locales/de'

const apiFetch = vi.fn()
vi.mock('@/utils/api', () => ({ apiFetch: (...a: unknown[]) => apiFetch(...a) }))
vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { propertyId: 'p' }, query: {} }),
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  RouterLink: defineComponent({ props: ['to'], setup: (_p, { slots }) => () => h('a', slots.default?.()) }),
}))

import OilDeliveries from '../OilDeliveries.vue'

const marked = {
  id: 1, delivered_at: '2026-10-22T07:30:00Z', liters: '800.00', total_price: null, price_per_liter: null,
  supplier: null, note: null, created_at: '2026-10-22T21:36:00Z', amount_confirmed: false,
  plausibility: { state: 'marked', expected_liters: 861, difference: -61, direction: 'too_little' },
}

function respond(url: string, init?: RequestInit) {
  if (url === '/api/properties/p') return { ok: true, json: async () => ({ my_role: 'admin' }) }
  if (init?.method === 'PATCH') return { ok: true, json: async () => ({ ...marked, amount_confirmed: true }) }
  return { ok: true, json: async () => [marked] }
}

async function mount() {
  const el = document.createElement('div')
  document.body.appendChild(el)
  const app = createApp(OilDeliveries)
  app.use(createPinia())
  app.use(createI18n({ legacy: false, locale: 'de', messages: { de } }))
  app.mount(el)
  await new Promise((r) => setTimeout(r, 0))
  await new Promise((r) => setTimeout(r, 0))
  return el
}

describe('OilDeliveries plausibility mark (spec 018)', () => {
  beforeEach(() => {
    apiFetch.mockReset()
    apiFetch.mockImplementation(async (url: string, init?: RequestInit) => respond(url, init))
  })

  it('shows the mark with the expected amount', async () => {
    const el = await mount()
    const mark = el.querySelector('[data-testid=plaus-1]')!.textContent!
    expect(mark).toContain('erwartet ca. 861 l')
    expect(mark).toContain('61 l zu wenig')
  })

  it('"Menge stimmt" sends amount_confirmed', async () => {
    const el = await mount()
    const accept = [...el.querySelectorAll('[data-testid=plaus-1] button')].find((b) => b.textContent!.includes('Menge stimmt')) as HTMLButtonElement
    accept.click()
    await new Promise((r) => setTimeout(r, 0))
    const patch = apiFetch.mock.calls.find((c) => c[1]?.method === 'PATCH')!
    expect(patch[0]).toBe('/api/properties/p/oil-deliveries/1')
    expect(JSON.parse(patch[1].body)).toEqual({ amount_confirmed: true })
  })
})

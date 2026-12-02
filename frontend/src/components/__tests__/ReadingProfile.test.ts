import { describe, expect, it, vi, beforeEach } from 'vitest'
import { createApp, nextTick } from 'vue'
import { createPinia } from 'pinia'
import { createI18n } from 'vue-i18n'
import de from '@/locales/de'

const apiFetch = vi.fn()
vi.mock('@/utils/api', () => ({ apiFetch: (...a: unknown[]) => apiFetch(...a) }))

import ReadingProfile from '../ReadingProfile.vue'
import ProfileImprove from '../ProfileImprove.vue'

const tick = () => new Promise((r) => setTimeout(r, 0))

async function mount(comp: any, props: Record<string, unknown>) {
  const el = document.createElement('div')
  document.body.appendChild(el)
  const app = createApp(comp, props)
  app.use(createPinia())
  app.use(createI18n({ legacy: false, locale: 'de', messages: { de } }))
  app.mount(el)
  await tick(); await nextTick()
  return el
}

const profile = { recognition: 'Water meter MOM', instruction: 'Read 5 drums.', digits: 8, decimals: 3, register: null }

describe('ReadingProfile (spec 019)', () => {
  beforeEach(() => apiFetch.mockReset())

  it('shows the profile and no edit buttons for read-only users', async () => {
    apiFetch.mockResolvedValue({ ok: true, json: async () => profile })
    const el = await mount(ReadingProfile, { propertyId: 'p', meterId: 'm', canWrite: false })
    expect(el.querySelector('[data-testid=profile-view]')!.textContent).toContain('Read 5 drums.')
    expect(el.querySelector('[data-testid=profile-edit]')).toBeNull()
  })

  it('propose fills the form; save sends PUT', async () => {
    apiFetch.mockImplementation(async (url: string, init?: RequestInit) => {
      if (String(url).endsWith('/propose')) return { ok: true, json: async () => ({ ...profile, instruction: 'Proposed.' }) }
      if (init?.method === 'PUT') return { ok: true, json: async () => JSON.parse(init.body as string) }
      return { ok: false, status: 404, json: async () => ({}) }
    })
    const el = await mount(ReadingProfile, { propertyId: 'p', meterId: 'm', canWrite: true })
    expect(el.textContent).toContain('Kein Ableseprofil')
    el.querySelector<HTMLButtonElement>('[data-testid=profile-propose]')!.click()
    await tick(); await nextTick()
    expect((el.querySelector('[data-testid=f-instruction]') as HTMLTextAreaElement).value).toBe('Proposed.')
    el.querySelector<HTMLButtonElement>('[data-testid=profile-save]')!.click()
    await tick(); await nextTick()
    const put = apiFetch.mock.calls.find((c) => c[1]?.method === 'PUT')!
    expect(put[0]).toBe('/api/properties/p/meters/m/profile')
    expect(JSON.parse(put[1].body).instruction).toBe('Proposed.')
  })
})

describe('ProfileImprove (spec 019)', () => {
  beforeEach(() => apiFetch.mockReset())

  it('shows the measurement and applies an offered proposal', async () => {
    const result = {
      proposal: { ...profile, instruction: 'Better.' },
      photos: [{ reading_id: 1, expected: '110.729', current: '1110.729', current_ok: false, proposed: '00110.729', proposed_ok: true }],
      current_ok: 0, proposed_ok: 1, offer: true, reason: null,
    }
    apiFetch.mockImplementation(async (url: string, init?: RequestInit) =>
      String(url).endsWith('/improve') ? { ok: true, json: async () => result } : { ok: true, json: async () => JSON.parse(init!.body as string) })
    const el = await mount(ProfileImprove, { propertyId: 'p', meterId: 'm', readingId: 1, value: '1110.729' })
    el.querySelector<HTMLButtonElement>('[data-testid=improve-run]')!.click()
    await tick(); await nextTick()
    expect(el.querySelector('[data-testid=improve-result]')!.textContent).toContain('aktuell 0 richtig, Vorschlag 1 richtig')
    el.querySelector<HTMLButtonElement>('[data-testid=improve-apply]')!.click()
    await tick()
    const put = apiFetch.mock.calls.find((c) => c[1]?.method === 'PUT')!
    expect(JSON.parse(put[1].body).instruction).toBe('Better.')
  })

  it('does not offer a worse proposal', async () => {
    apiFetch.mockResolvedValue({ ok: true, json: async () => ({
      proposal: profile, photos: [], current_ok: 2, proposed_ok: 1, offer: false, reason: 'worse_on_stored_photos' }) })
    const el = await mount(ProfileImprove, { propertyId: 'p', meterId: 'm', readingId: 1, value: '1' })
    el.querySelector<HTMLButtonElement>('[data-testid=improve-run]')!.click()
    await tick(); await nextTick()
    expect(el.querySelector('[data-testid=not-offered]')!.textContent).toContain('schlechter')
    expect(el.querySelector('[data-testid=improve-apply]')).toBeNull()
  })
})

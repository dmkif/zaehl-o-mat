<template>
  <div data-testid="reading-profile">
    <p v-if="error" class="text-sm text-red-600 dark:text-red-400 mb-2" role="alert">{{ error }}</p>
    <template v-if="!editing">
      <p v-if="!profile" class="text-sm text-gray-500 dark:text-gray-400">{{ $t('profile.none') }}</p>
      <div v-else class="text-sm space-y-1" data-testid="profile-view">
        <p><span class="text-gray-500">{{ $t('profile.recognition') }}:</span> {{ profile.recognition }}</p>
        <p><span class="text-gray-500">{{ $t('profile.instruction') }}:</span> {{ profile.instruction }}</p>
        <p class="text-gray-500">
          {{ $t('profile.digits') }}: {{ profile.digits ?? '–' }} · {{ $t('profile.decimals') }}: {{ profile.decimals ?? '–' }}
          <template v-if="profile.register"> · {{ $t('profile.register') }}: {{ profile.register }}</template>
        </p>
      </div>
      <div v-if="canWrite" class="flex gap-2 mt-3 flex-wrap">
        <button class="px-3 py-1.5 text-sm rounded-lg border dark:border-gray-600" data-testid="profile-edit" @click="startEdit()">{{ $t('profile.edit') }}</button>
        <button class="px-3 py-1.5 text-sm rounded-lg bg-brand-600 hover:bg-brand-700 text-white" :disabled="busy" data-testid="profile-propose" @click="propose">
          {{ busy ? $t('profile.proposing') : $t('profile.propose') }}
        </button>
      </div>
    </template>
    <form v-else class="space-y-3" @submit.prevent="save">
      <label class="block text-sm">{{ $t('profile.recognition') }}
        <textarea v-model="form.recognition" maxlength="300" rows="2" required data-testid="f-recognition"
          class="mt-1 w-full rounded-lg border dark:bg-gray-700 dark:border-gray-600 px-3 py-2" />
      </label>
      <label class="block text-sm">{{ $t('profile.instruction') }}
        <textarea v-model="form.instruction" maxlength="800" rows="4" required data-testid="f-instruction"
          class="mt-1 w-full rounded-lg border dark:bg-gray-700 dark:border-gray-600 px-3 py-2" />
      </label>
      <div class="grid grid-cols-3 gap-2">
        <label class="block text-sm">{{ $t('profile.digits') }}
          <input v-model.number="form.digits" type="number" min="1" max="12" class="mt-1 w-full rounded-lg border dark:bg-gray-700 dark:border-gray-600 px-2 py-1" />
        </label>
        <label class="block text-sm">{{ $t('profile.decimals') }}
          <input v-model.number="form.decimals" type="number" min="0" max="6" class="mt-1 w-full rounded-lg border dark:bg-gray-700 dark:border-gray-600 px-2 py-1" />
        </label>
        <label class="block text-sm">{{ $t('profile.register') }}
          <input v-model="form.register" maxlength="16" class="mt-1 w-full rounded-lg border dark:bg-gray-700 dark:border-gray-600 px-2 py-1" />
        </label>
      </div>
      <div class="flex gap-2 flex-wrap">
        <button type="submit" class="px-3 py-1.5 text-sm rounded-lg bg-brand-600 hover:bg-brand-700 text-white" :disabled="busy" data-testid="profile-save">{{ $t('profile.save') }}</button>
        <button type="button" class="px-3 py-1.5 text-sm rounded-lg border dark:border-gray-600" @click="editing = false">{{ $t('common.cancel') }}</button>
        <button v-if="profile" type="button" class="px-3 py-1.5 text-sm rounded-lg border border-red-300 text-red-600" :disabled="busy" @click="remove">{{ $t('profile.delete') }}</button>
      </div>
    </form>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { useAuthStore } from '@/stores/auth'
import { apiFetch } from '@/utils/api'
import { formatApiError } from '@/utils/oilDeliveries'

export interface Profile {
  recognition: string
  instruction: string
  digits: number | null
  decimals: number | null
  register: string | null
}

const props = defineProps<{ propertyId: string; meterId: string; canWrite: boolean }>()
const emit = defineEmits<{ (e: 'changed', profile: Profile | null): void }>()
const { t } = useI18n()
const authStore = useAuthStore()
const url = `/api/properties/${encodeURIComponent(props.propertyId)}/meters/${encodeURIComponent(props.meterId)}/profile`

const profile = ref<Profile | null>(null)
const editing = ref(false)
const busy = ref(false)
const error = ref('')
const form = ref<Profile>({ recognition: '', instruction: '', digits: null, decimals: null, register: null })

function headers(json = false): Record<string, string> {
  const h: Record<string, string> = { Authorization: `Bearer ${authStore.token}` }
  if (json) h['Content-Type'] = 'application/json'
  return h
}

async function fail(res: Response) {
  let detail: unknown = null
  try { detail = (await res.json())?.detail } catch { /* no body */ }
  error.value = formatApiError(detail, t('profile.error'))
}

async function load() {
  const res = await apiFetch(url, { headers: headers() })
  profile.value = res.ok ? await res.json() : null
}

function startEdit(from?: Partial<Profile>) {
  const base = from ?? profile.value ?? {}
  form.value = {
    recognition: base.recognition ?? '', instruction: base.instruction ?? '',
    digits: base.digits ?? null, decimals: base.decimals ?? null, register: base.register ?? null,
  }
  editing.value = true
}

async function propose() {
  busy.value = true
  error.value = ''
  try {
    const res = await apiFetch(`${url}/propose`, { method: 'POST', headers: headers(true), body: '{}' })
    if (res.ok) startEdit(await res.json())
    else await fail(res)
  } catch (e) {
    error.value = e instanceof Error ? e.message : t('profile.error')
  } finally {
    busy.value = false
  }
}

async function save() {
  busy.value = true
  error.value = ''
  const body = { ...form.value, register: form.value.register?.trim() || null }
  try {
    const res = await apiFetch(url, { method: 'PUT', headers: headers(true), body: JSON.stringify(body) })
    if (res.ok) {
      profile.value = await res.json()
      editing.value = false
      emit('changed', profile.value)
    } else await fail(res)
  } finally {
    busy.value = false
  }
}

async function remove() {
  busy.value = true
  try {
    const res = await apiFetch(url, { method: 'DELETE', headers: headers() })
    if (res.ok) {
      profile.value = null
      editing.value = false
      emit('changed', null)
    } else await fail(res)
  } finally {
    busy.value = false
  }
}

onMounted(load)
defineExpose({ load, profile })
</script>

<template>
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/50" data-testid="profile-improve" @click.self="$emit('close')">
    <div class="bg-white dark:bg-gray-800 rounded-xl shadow-xl p-6 w-full max-w-lg mx-4 max-h-[90vh] overflow-y-auto" role="dialog" aria-modal="true">
      <h3 class="font-semibold text-lg mb-3">{{ $t('profile.improve_title') }}</h3>
      <label class="block text-sm">{{ $t('profile.correct_value') }}
        <input v-model="correct" inputmode="decimal" data-testid="correct-value"
          class="mt-1 w-full rounded-lg border dark:bg-gray-700 dark:border-gray-600 px-3 py-2 font-mono" />
      </label>
      <p v-if="busy" class="text-sm text-gray-500 mt-3">{{ $t('profile.improving') }}</p>
      <p v-if="error" class="text-sm text-red-600 dark:text-red-400 mt-3" role="alert">{{ error }}</p>

      <div v-if="result" class="mt-4 text-sm" data-testid="improve-result">
        <p class="font-medium">{{ $t('profile.measure', { cur: result.current_ok, prop: result.proposed_ok, n: result.photos.length }) }}</p>
        <p class="mt-2 whitespace-pre-line rounded-lg bg-gray-50 dark:bg-gray-700/50 p-2">{{ result.proposal.instruction }}</p>
        <table class="w-full mt-2 text-xs">
          <thead><tr class="text-gray-500"><th class="text-left">{{ $t('profile.expected') }}</th><th class="text-right">{{ $t('profile.current') }}</th><th class="text-right">{{ $t('profile.proposed') }}</th></tr></thead>
          <tbody>
            <tr v-for="row in result.photos" :key="row.reading_id">
              <td class="font-mono">{{ row.expected }}</td>
              <td class="text-right font-mono" :class="row.current_ok ? 'text-green-600' : 'text-red-600'">{{ row.current ?? '–' }}</td>
              <td class="text-right font-mono" :class="row.proposed_ok ? 'text-green-600' : 'text-red-600'">{{ row.proposed ?? '–' }}</td>
            </tr>
          </tbody>
        </table>
        <p v-if="!result.offer" class="mt-2 text-yellow-700 dark:text-yellow-300" data-testid="not-offered">
          {{ result.reason === 'worse_on_stored_photos' ? $t('profile.not_offered_worse') : $t('profile.not_offered_corrected') }}
        </p>
      </div>

      <div class="flex gap-2 justify-end mt-5">
        <button class="px-3 py-2 text-sm rounded-lg border dark:border-gray-600" @click="$emit('close')">{{ $t('common.close') }}</button>
        <button v-if="!result" class="px-3 py-2 text-sm rounded-lg bg-brand-600 hover:bg-brand-700 text-white" :disabled="busy || !correct" data-testid="improve-run" @click="run">{{ $t('profile.improve_run') }}</button>
        <button v-else-if="result.offer" class="px-3 py-2 text-sm rounded-lg bg-brand-600 hover:bg-brand-700 text-white" :disabled="busy" data-testid="improve-apply" @click="apply">{{ $t('profile.apply') }}</button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useAuthStore } from '@/stores/auth'
import { apiFetch } from '@/utils/api'
import { formatApiError } from '@/utils/oilDeliveries'

const props = defineProps<{ propertyId: string; meterId: string; readingId: number; value: string }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'applied'): void }>()
const { t } = useI18n()
const authStore = useAuthStore()
const url = `/api/properties/${encodeURIComponent(props.propertyId)}/meters/${encodeURIComponent(props.meterId)}/profile`

const correct = ref(String(props.value))
const busy = ref(false)
const error = ref('')
const result = ref<any>(null)

async function call(path: string, method: string, body: unknown) {
  const res = await apiFetch(`${url}${path}`, {
    method,
    headers: { Authorization: `Bearer ${authStore.token}`, 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (res.ok) return res.json()
  let detail: unknown = null
  try { detail = (await res.json())?.detail } catch { /* no body */ }
  throw new Error(formatApiError(detail, t('profile.error')))
}

async function run() {
  busy.value = true
  error.value = ''
  try {
    result.value = await call('/improve', 'POST', { reading_id: props.readingId, correct_value: correct.value.trim() })
  } catch (e) {
    error.value = e instanceof Error ? e.message : t('profile.error')
  } finally {
    busy.value = false
  }
}

async function apply() {
  busy.value = true
  try {
    await call('', 'PUT', result.value.proposal)
    emit('applied')
  } catch (e) {
    error.value = e instanceof Error ? e.message : t('profile.error')
  } finally {
    busy.value = false
  }
}
</script>

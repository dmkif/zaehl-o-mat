<template>
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/50" data-testid="delivery-question" @click.self="$emit('close')">
    <div class="bg-white dark:bg-gray-800 rounded-xl shadow-xl p-6 w-full max-w-md mx-4" role="dialog" aria-modal="true">
      <h3 class="font-semibold text-lg mb-2">⛽ {{ $t('delivery_q.title') }}</h3>
      <p class="text-sm text-gray-600 dark:text-gray-300">
        {{ $t('delivery_q.text', { rise: question.rise, from: fmt(question.from_at), to: fmt(question.to_at) }) }}
      </p>
      <p class="text-sm text-gray-500 dark:text-gray-400 mt-1" data-testid="explain">
        <template v-if="question.estimated_consumption != null">
          {{ $t('delivery_q.explain', { rise: question.rise, used: question.estimated_consumption, days: intervalDays(question), suggested: question.suggested_liters }) }}
        </template>
        <template v-else>{{ $t('delivery_q.explain_no_rate', { rise: question.rise }) }}</template>
      </p>

      <template v-if="question.can_record">
        <div class="space-y-3 mt-4">
          <label class="block text-sm">
            {{ $t('oil.liters') }}
            <input v-model.number="liters" type="number" min="1" step="1" data-testid="liters"
              class="mt-1 w-full rounded-lg border dark:bg-gray-700 dark:border-gray-600 px-3 py-2" />
          </label>
          <p v-if="liters && deviates(liters, question.suggested_liters)" class="text-xs text-yellow-700 dark:text-yellow-300" data-testid="deviation">
            {{ $t('delivery_q.deviation', { expected: question.suggested_liters }) }}
          </p>
          <label class="block text-sm">
            {{ $t('oil.delivered_at') }}
            <input v-model="deliveredAt" type="datetime-local" data-testid="delivered-at"
              class="mt-1 w-full rounded-lg border dark:bg-gray-700 dark:border-gray-600 px-3 py-2" />
          </label>
          <label class="block text-sm">
            {{ $t('oil.total_price') }}
            <input v-model.number="totalPrice" type="number" min="0" step="0.01"
              class="mt-1 w-full rounded-lg border dark:bg-gray-700 dark:border-gray-600 px-3 py-2" />
          </label>
          <label class="block text-sm">
            {{ $t('oil.supplier') }}
            <input v-model="supplier" type="text" maxlength="255"
              class="mt-1 w-full rounded-lg border dark:bg-gray-700 dark:border-gray-600 px-3 py-2" />
          </label>
        </div>
      </template>
      <p v-else class="text-sm text-gray-600 dark:text-gray-300 mt-4" data-testid="no-rights">{{ $t('delivery_q.no_rights') }}</p>

      <p v-if="error" class="text-sm text-red-600 dark:text-red-400 mt-3" role="alert">{{ error }}</p>

      <div class="flex gap-2 justify-end mt-5 flex-wrap">
        <button class="px-3 py-2 text-sm rounded-lg border border-gray-300 dark:border-gray-600" data-testid="later" @click="$emit('close')">
          {{ $t('delivery_q.later') }}
        </button>
        <button v-if="question.can_record" class="px-3 py-2 text-sm rounded-lg border border-gray-300 dark:border-gray-600"
          :disabled="busy" data-testid="reading-error" @click="dismiss">
          {{ $t('delivery_q.reading_error') }}
        </button>
        <button v-if="question.can_record" class="px-3 py-2 text-sm rounded-lg bg-brand-600 hover:bg-brand-700 text-white font-semibold"
          :disabled="busy" data-testid="record" @click="record">
          {{ $t('delivery_q.record') }}
        </button>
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
import { dateInRange, deviates, intervalDays, toLocalInput, type DeliveryQuestion } from '@/utils/deliveryQuestion'

const props = defineProps<{ question: DeliveryQuestion }>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'done'): void }>()

const { t } = useI18n()
const authStore = useAuthStore()
const liters = ref<number | null>(props.question.suggested_liters)
const deliveredAt = ref(toLocalInput(props.question.to_at))
const totalPrice = ref<number | null>(null)
const supplier = ref('')
const busy = ref(false)
const error = ref('')

const base = `/api/properties/${encodeURIComponent(props.question.property_id)}/oil-deliveries`

function fmt(iso: string) {
  return new Date(iso).toLocaleDateString('de-DE')
}

async function send(url: string, body: unknown) {
  busy.value = true
  error.value = ''
  try {
    const res = await apiFetch(url, {
      method: 'POST',
      headers: { Authorization: `Bearer ${authStore.token}`, 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
    if (res.ok) {
      emit('done')
      return
    }
    let detail: unknown = null
    try { detail = (await res.json())?.detail } catch { /* no body */ }
    error.value = formatApiError(detail, t('delivery_q.error'))
  } catch (e) {
    error.value = e instanceof Error ? e.message : t('delivery_q.error')
  } finally {
    busy.value = false
  }
}

function record() {
  const iso = new Date(deliveredAt.value).toISOString()
  if (!dateInRange(iso, props.question)) {
    error.value = t('delivery_q.date_out_of_range')
    return
  }
  if (!liters.value || liters.value <= 0) {
    error.value = t('oil.err_liters_invalid')
    return
  }
  const body: Record<string, unknown> = { delivered_at: iso, liters: liters.value }
  if (totalPrice.value) body.total_price = totalPrice.value
  if (supplier.value.trim()) body.supplier = supplier.value.trim()
  send(`${base}/`, body)
}

function dismiss() {
  send(`${base}/probable/dismiss`, {
    from_reading_id: props.question.from_reading_id,
    to_reading_id: props.question.to_reading_id,
  })
}
</script>

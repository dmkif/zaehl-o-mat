<template>
  <div>
    <h1 class="text-2xl font-bold mb-6">{{ $t('dashboard.title') }}</h1>

    <div v-if="loading" class="text-gray-500 dark:text-gray-400">{{ $t('common.loading') }}</div>

    <template v-else>
      <!-- Stats row -->
      <div class="grid grid-cols-2 md:grid-cols-4 gap-4 mb-8">
        <StatCard :label="$t('dashboard.properties')" :value="summary?.property_count" />
        <StatCard :label="$t('dashboard.meters')" :value="summary?.active_meter_count" />
        <StatCard
          :label="$t('dashboard.oil_price')"
          :value="summary?.oil_market_price?.price_per_100l ? `${summary.oil_market_price.price_per_100l} € / 100L` : '–'"
          :sub="summary?.oil_market_price?.date ? new Date(summary.oil_market_price.date + 'T00:00:00').toLocaleDateString('de-DE') : undefined"
        >
          <template #suffix>
            <span
              v-if="summary?.oil_market_price?.buy_signal"
              :title="buySignalTooltip"
              class="ml-2 text-xl cursor-help"
            >{{ buySignalEmoji }}</span>
          </template>
        </StatCard>
      </div>

      <!-- Meter cards -->
      <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        <MeterCard
          v-for="m in summary?.meters"
          :key="m.meter_id"
          :meter="m"
        >
          <template #extra>
            <div v-if="m.avg_daily_consumption_365d != null" class="text-sm text-gray-500 dark:text-gray-400 mt-1">
              ∅ {{ formatConsumption(m.avg_daily_consumption_365d) }} {{ m.unit }}/Tag
            </div>
            <TrendLine :meter="m" />
          </template>
        </MeterCard>
      </div>

      <!-- Statistics per property and overall (feature 015) -->
      <div
        v-if="summary?.statistics?.overall"
        class="mt-6 p-4 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800"
        data-testid="overall-statistics"
      >
        <h2 class="text-lg font-semibold mb-3">{{ $t('stats.overall_title') }}</h2>
        <TypeStatistics :types="summary.statistics.overall" overall />
      </div>
      <template v-for="(entry, propId) in summary?.statistics?.by_property" :key="`stats-${propId}`">
        <div class="mt-6 p-4 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800" :data-testid="`property-statistics-${propId}`">
          <h2 class="text-lg font-semibold mb-3">{{ entry.name }}</h2>
          <TypeStatistics :types="entry.types" />
        </div>
      </template>

      <!-- Consumption per month for a property or all (feature 015) -->
      <div v-if="propertyOptions.length" class="mt-6 p-4 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800">
        <div class="flex items-center justify-between mb-3 gap-3 flex-wrap">
          <h2 class="text-lg font-semibold">{{ $t('stats.monthly_title') }}</h2>
          <label v-if="propertyOptions.length > 1" class="text-sm flex items-center gap-2">
            {{ $t('stats.scope_label') }}
            <select v-model="monthlyScope" class="rounded-lg border dark:bg-gray-700 dark:border-gray-600 px-2 py-1" data-testid="monthly-scope">
              <option value="">{{ $t('stats.scope_all') }}</option>
              <option v-for="o in propertyOptions" :key="o.id" :value="o.id">{{ o.name }}</option>
            </select>
          </label>
        </div>
        <MonthlyConsumption :property-id="monthlyScope || undefined" />
        <h3 class="font-medium mt-4 mb-2">{{ $t('stats.yearly_title') }}</h3>
        <YearlySummary :property-id="monthlyScope || undefined" />
      </div>

      <!-- Recorded deliveries that do not fit the readings (feature 018) -->
      <div
        v-for="w in summary?.oil_delivery_warnings ?? []"
        :key="`dw-${w.delivery_id}`"
        class="mt-6 p-4 rounded-lg border border-yellow-300 dark:border-yellow-700 bg-yellow-50 dark:bg-yellow-900/20"
        role="status"
        :data-testid="`delivery-warning-${w.delivery_id}`"
      >
        <p class="text-sm text-gray-700 dark:text-gray-200">
          ⛽ {{ $t('oil.plaus_dashboard', { date: formatDate(w.delivered_at), liters: formatConsumption(w.liters), expected: w.expected_liters }) }}
        </p>
        <RouterLink :to="`/properties/${w.property_id}/oil-deliveries`" class="inline-block mt-2 text-sm text-brand-600 hover:underline">{{ $t('oil.title') }} →</RouterLink>
      </div>

      <!-- Probable oil deliveries (level rose between two readings) -->
      <div
        v-for="p in probableDeliveries"
        :key="`${p.from_reading_id}-${p.to_reading_id}`"
        class="mt-6 p-4 rounded-lg border border-yellow-300 dark:border-yellow-700 bg-yellow-50 dark:bg-yellow-900/20"
        role="status"
      >
        <h2 class="text-lg font-semibold mb-1">⛽ {{ $t('oil.probable_title') }}</h2>
        <p class="text-sm text-gray-700 dark:text-gray-200">
          {{ $t('oil.probable_text', { from: formatDate(p.from_at), to: formatDate(p.to_at), liters: formatConsumption(p.estimated_liters) }) }}
        </p>
        <p v-if="probableError?.key === probableKey(p)" class="text-sm text-red-600 dark:text-red-400 mt-1" role="alert">
          {{ probableError.message }}
        </p>
        <div v-if="canWriteProperty(propertyIdOf(p))" class="flex gap-2 mt-3 flex-wrap">
          <button
            @click="confirmProbable(p)"
            class="px-3 py-1.5 bg-brand-600 hover:bg-brand-700 text-white rounded-lg text-sm font-medium transition"
          >{{ $t('oil.probable_confirm') }}</button>
          <button
            :disabled="dismissing === probableKey(p)"
            @click="dismissProbable(p)"
            class="px-3 py-1.5 rounded-lg border dark:border-gray-600 text-sm font-medium"
          >{{ $t('oil.probable_dismiss') }}</button>
        </div>
      </div>

      <!-- Heizöltank section per property -->
      <template v-for="(days, propId) in summary?.oil_reichweite" :key="propId">
        <div v-if="days != null" class="mt-6 p-4 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800">
          <h2 class="text-lg font-semibold mb-3">⛽ Heizöltank</h2>
          <p class="text-sm text-gray-600 dark:text-gray-300" data-testid="range-year">
            {{ $t('stats.range_year') }}: <span class="font-semibold">{{ $t('stats.range_days', { n: days }) }}</span>
          </p>
          <p v-if="summary?.oil_reichweite_30d?.[propId] != null" class="text-sm text-gray-600 dark:text-gray-300" data-testid="range-30d">
            {{ $t('stats.range_30d') }}: <span class="font-semibold">{{ $t('stats.range_days', { n: summary.oil_reichweite_30d[propId] }) }}</span>
          </p>
          <div class="mt-2 w-full bg-gray-200 dark:bg-gray-700 rounded-full h-3">
            <div
              class="h-3 rounded-full transition-all"
              :class="days > 60 ? 'bg-green-500' : days > 20 ? 'bg-yellow-500' : 'bg-red-500'"
              :style="{ width: `${Math.min(100, (days / 365) * 100).toFixed(1)}%` }"
            />
          </div>
        </div>
      </template>

      <!-- Verbrauch nach Zählerart section per property -->
      <template v-for="(agg, propId) in typeAggregates" :key="propId">
        <div v-if="agg?.aggregates?.length" class="mt-6 p-4 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800">
          <h2 class="text-lg font-semibold mb-3">Verbrauch nach Zählerart (letzte 365 Tage)</h2>
          <table class="w-full text-sm">
            <thead>
              <tr class="text-left text-gray-500 dark:text-gray-400 border-b border-gray-200 dark:border-gray-700">
                <th class="pb-1 pr-4">Zählertyp</th>
                <th class="pb-1 pr-4">Verbrauch</th>
                <th class="pb-1">Einheit</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in agg.aggregates" :key="row.meter_type" class="border-b border-gray-100 dark:border-gray-700 last:border-0">
                <td class="py-1 pr-4">{{ $t(`meter_types.${row.meter_type}`) || row.meter_type }}</td>
                <td class="py-1 pr-4 font-mono">{{ formatConsumption(row.total_consumption) }}</td>
                <td class="py-1">{{ row.unit }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>

      <!-- Heizöl Preisverlauf + Prognose -->
      <div
        v-if="oilPriceHistory && oilPriceHistory.history.length >= 2"
        class="mt-6 p-4 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800"
      >
        <h2 class="text-lg font-semibold mb-3">📈 Heizöl Preisverlauf &amp; Prognose (90 Tage)</h2>
        <VueApexCharts
          type="line"
          height="280"
          :options="oilChartOptions"
          :series="oilChartSeries"
        />
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, computed } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { formatApiError } from '@/utils/oilDeliveries'
import { useAuthStore } from '@/stores/auth'
import { apiFetch } from '@/utils/api'
import { permsFor } from '@/utils/propertyRole'
import StatCard from '@/components/StatCard.vue'
import MeterCard from '@/components/MeterCard.vue'
import TrendLine from '@/components/TrendLine.vue'
import TypeStatistics from '@/components/TypeStatistics.vue'
import MonthlyConsumption from '@/components/MonthlyConsumption.vue'
import YearlySummary from '@/components/YearlySummary.vue'
import VueApexCharts from 'vue3-apexcharts'

const authStore = useAuthStore()
const router = useRouter()
const { t } = useI18n()
const loading = ref(true)
const summary = ref<any>(null)
// property id -> caller's role in it (GET /api/properties `my_role`); decides who sees the write buttons
const propertyRoles = ref<Map<string, string>>(new Map())
const typeAggregates = ref<Record<string, any>>({})
const monthlyScope = ref('')  // '' = all accessible properties
const propertyOptions = computed(() =>
  Object.entries(summary.value?.statistics?.by_property ?? {}).map(([id, e]: [string, any]) => ({ id, name: e.name })),
)
const oilPriceHistory = ref<{ history: Array<{date: string; price: number}>; forecast: Array<{date: string; price: number}> } | null>(null)

// ── Buy signal ────────────────────────────────────────────────────────────────

const buySignalEmoji = computed(() => {
  const signal = summary.value?.oil_market_price?.buy_signal?.signal
  if (signal === 'buy') return '🟢'
  if (signal === 'avoid') return '🔴'
  if (signal === 'wait') return '🟡'
  return '⚫'
})

const buySignalEmoji_label: Record<string, string> = {
  buy: 'Kaufen',
  avoid: 'Zu teuer',
  wait: 'Abwarten',
  insufficient_data: 'Keine Daten',
}

const buySignalTooltip = computed(() => {
  const bs = summary.value?.oil_market_price?.buy_signal
  if (!bs) return ''
  const label = buySignalEmoji_label[bs.signal] ?? bs.signal
  const parts = [label]
  if (bs.pct_vs_avg_90d != null) parts.push(`∅90T: ${bs.pct_vs_avg_90d > 0 ? '+' : ''}${bs.pct_vs_avg_90d}%`)
  if (bs.pct_vs_seasonal != null) parts.push(`Saison: ${bs.pct_vs_seasonal > 0 ? '+' : ''}${bs.pct_vs_seasonal}%`)
  parts.push(`Konfidenz: ${bs.confidence}`)
  return parts.join(' | ')
})

// ── Oil price chart ───────────────────────────────────────────────────────────

const oilChartSeries = computed(() => [
  {
    name: 'Marktpreis',
    data: (oilPriceHistory.value?.history ?? []).map(h => ({
      x: new Date(h.date + 'T00:00:00').getTime(),
      y: h.price,
    })),
  },
  {
    name: 'Prognose',
    data: (oilPriceHistory.value?.forecast ?? []).map(f => ({
      x: new Date(f.date + 'T00:00:00').getTime(),
      y: f.price,
    })),
  },
])

const oilChartOptions = computed(() => ({
  chart: { id: 'oil-price', toolbar: { show: false }, animations: { enabled: false } },
  xaxis: { type: 'datetime' as const, labels: { datetimeFormatter: { day: 'dd.MM.' } } },
  yaxis: { labels: { formatter: (v: number) => `${v.toFixed(0)} €` }, title: { text: '€ / 100L' } },
  stroke: { width: [2, 2], dashArray: [0, 6] },
  colors: ['#3b82f6', '#f59e0b'],
  tooltip: { x: { format: 'dd.MM.yyyy' } },
  legend: { show: true },
  grid: { borderColor: '#e5e7eb' },
}))

// ── Probable oil deliveries ───────────────────────────────────────────────────

const probableDeliveries = computed<any[]>(() => summary.value?.oil_probable_deliveries ?? [])
const dismissing = ref('')
const probableError = ref<{ key: string; message: string } | null>(null)

function probableKey(p: any): string {
  return `${p.from_reading_id}-${p.to_reading_id}`
}

/** property_id from the entry if the API sends it, else via the meter in the summary. */
function propertyIdOf(p: any): string | undefined {
  return p.property_id ?? summary.value?.meters?.find((m: any) => m.meter_id === p.meter_id)?.property_id
}

function canWriteProperty(pid: string | undefined): boolean {
  return !!pid && permsFor(propertyRoles.value.get(pid)).canWrite
}

function formatDate(iso: string): string {
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleDateString('de-DE')
}

function confirmProbable(p: any) {
  const pid = propertyIdOf(p)
  if (!pid) return
  router.push({
    path: `/properties/${pid}/oil-deliveries`,
    query: { prefill_at: p.to_at, prefill_liters: String(p.estimated_liters) },
  })
}

async function dismissProbable(p: any) {
  const pid = propertyIdOf(p)
  if (!pid) return
  const key = probableKey(p)
  dismissing.value = key
  probableError.value = null
  try {
    const res = await apiFetch(`/api/properties/${encodeURIComponent(pid)}/oil-deliveries/probable/dismiss`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${authStore.token}`, 'Content-Type': 'application/json' },
      body: JSON.stringify({ from_reading_id: p.from_reading_id, to_reading_id: p.to_reading_id }),
    })
    if (res.ok) {
      summary.value.oil_probable_deliveries = probableDeliveries.value.filter((x) => probableKey(x) !== key)
    } else {
      let detail: unknown = null
      try { detail = (await res.json())?.detail } catch { /* no body */ }
      probableError.value = { key, message: formatApiError(detail, t('oil.probable_error')) }
    }
  } catch (e) {
    probableError.value = { key, message: e instanceof Error ? e.message : t('oil.probable_error') }
  } finally {
    dismissing.value = ''
  }
}

// ── Helpers ───────────────────────────────────────────────────────────────────

function formatConsumption(val: number): string {
  if (val >= 1000) return val.toLocaleString('de-DE', { maximumFractionDigits: 0 })
  if (val >= 10) return val.toLocaleString('de-DE', { maximumFractionDigits: 1 })
  return val.toLocaleString('de-DE', { maximumFractionDigits: 3 })
}

// ── Data loading ──────────────────────────────────────────────────────────────

async function fetchTypeAggregates(propId: string) {
  const res = await apiFetch(`/api/dashboard/property/${propId}/type-aggregates`, {
    headers: { Authorization: `Bearer ${authStore.token}` },
  })
  if (res.ok) {
    typeAggregates.value[propId] = await res.json()
  }
}

async function fetchPropertyRoles() {
  try {
    const res = await apiFetch('/api/properties', { headers: { Authorization: `Bearer ${authStore.token}` } })
    if (res.ok) {
      const list = await res.json()
      propertyRoles.value = new Map(list.map((p: any) => [p.id, p.my_role]))
    }
  } catch { /* no roles: write buttons stay hidden */ }
}

onMounted(async () => {
  try {
    void fetchPropertyRoles()
    const res = await apiFetch('/api/dashboard/summary', {
      headers: { Authorization: `Bearer ${authStore.token}` },
    })
    if (res.ok) {
      summary.value = await res.json()
      // Fetch type aggregates for each unique property
      const propIds = [...new Set(summary.value?.meters?.map((m: any) => m.property_id) ?? [])] as string[]
      await Promise.all(propIds.map(fetchTypeAggregates))
    }
    const histRes = await apiFetch('/api/dashboard/oil-price-history?days=90', {
      headers: { Authorization: `Bearer ${authStore.token}` },
    })
    if (histRes.ok) {
      oilPriceHistory.value = await histRes.json()
    }
  } finally {
    loading.value = false
  }
})
</script>

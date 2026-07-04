<script setup>
import { computed, onMounted, ref } from 'vue'
import { api } from '@/api/client'
import DataTable from './DataTable.vue'
import BarChart from './BarChart.vue'

const METRICS = [
  { value: 'closure_rate', label: '폐업률', ascending: false, color: '#f85149', rate: true },
  { value: 'survival_3y', label: '3년 생존율', ascending: true, color: '#3fb950', rate: true },
  { value: 'store_count', label: '점포수', ascending: false, color: '#4da3ff', rate: false },
  { value: 'avg_operating_months', label: '평균 영업기간', ascending: true, color: '#d29922', rate: false },
]
const columns = [
  { key: 'rank', label: '#' },
  { key: 'industry', label: '업종' },
  { key: 'store_count', label: '점포수' },
  { key: 'closure_rate', label: '폐업률' },
  { key: 'survival_3y', label: '3년생존' },
]

const metric = ref('closure_rate')
const rows = ref([])
const error = ref('')

const currentMetric = computed(() => METRICS.find((m) => m.value === metric.value))

// 선택 지표를 업종별 가로 막대로. 표와 같은 순위(API 정렬) 유지.
const chartData = computed(() => ({
  labels: rows.value.map((r) => r.industry),
  datasets: [
    {
      label: currentMetric.value.label,
      data: rows.value.map((r) => r[metric.value]),
      backgroundColor: currentMetric.value.color,
      borderRadius: 3,
    },
  ],
}))
const chartOptions = computed(() => ({
  indexAxis: 'y', // 가로 막대(한글 업종명은 y축이 가독성↑).
  responsive: true,
  maintainAspectRatio: false,
  plugins: { legend: { display: false } },
  scales: {
    x: {
      beginAtZero: true,
      ...(currentMetric.value.rate ? { max: 1 } : {}),
      ticks: { color: '#8b97a7' },
      grid: { color: '#30363d' },
    },
    y: { ticks: { color: '#8b97a7' }, grid: { display: false } },
  },
}))

async function load() {
  error.value = ''
  try {
    const m = METRICS.find((x) => x.value === metric.value)
    rows.value = await api.top10(metric.value, 10, m.ascending)
  } catch (e) {
    error.value = e.message
  }
}
onMounted(load)
</script>

<template>
  <section class="card">
    <div class="mb-3 flex items-center justify-between">
      <h2 class="card-title mb-0">업종 Top 10</h2>
      <select v-model="metric" class="field w-40" @change="load">
        <option v-for="m in METRICS" :key="m.value" :value="m.value">{{ m.label }}</option>
      </select>
    </div>
    <p v-if="error" class="text-sm text-bad">{{ error }}</p>
    <div v-if="rows.length" class="mb-3 h-72">
      <BarChart :data="chartData" :options="chartOptions" />
    </div>
    <DataTable :columns="columns" :rows="rows" />
  </section>
</template>

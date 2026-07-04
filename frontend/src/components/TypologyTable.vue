<script setup>
import { computed, onMounted, ref } from 'vue'
import { api } from '@/api/client'
import DataTable from './DataTable.vue'
import BarChart from './BarChart.vue'

const BYS = [
  { value: 'is_franchise', label: '프랜차이즈 vs 독립' },
  { value: 'motive_type', label: '창업동기' },
  { value: 'founding_type', label: '창업형태' },
  { value: 'region', label: '지역' },
  { value: 'category', label: '업종 대분류' },
]
const columns = [
  { key: 'group', label: '그룹' },
  { key: 'n', label: 'n' },
  { key: 'closure_rate', label: '폐업률' },
  { key: 'survival_3y', label: '3년생존' },
  { key: 'avg_operating_months', label: '평균영업(월)' },
]

const by = ref('is_franchise')
const rows = ref([])
const error = ref('')

// 그룹별 폐업률 vs 3년생존(둘 다 0~1 척도 → 같은 축). 개수·개월은 표에 유지(척도 상이).
const chartData = computed(() => ({
  labels: rows.value.map((r) => r.group),
  datasets: [
    {
      label: '폐업률',
      data: rows.value.map((r) => r.closure_rate),
      backgroundColor: '#f85149',
      borderRadius: 3,
    },
    {
      label: '3년생존',
      data: rows.value.map((r) => r.survival_3y),
      backgroundColor: '#3fb950',
      borderRadius: 3,
    },
  ],
}))
const chartOptions = {
  responsive: true,
  maintainAspectRatio: false,
  plugins: { legend: { labels: { color: '#c9d1d9' } } },
  scales: {
    y: { min: 0, max: 1, ticks: { color: '#8b97a7' }, grid: { color: '#30363d' } },
    x: { ticks: { color: '#8b97a7' }, grid: { display: false } },
  },
}

async function load() {
  error.value = ''
  try {
    rows.value = await api.typology(by.value)
  } catch (e) {
    error.value = e.message
  }
}
onMounted(load)
</script>

<template>
  <section class="card">
    <div class="mb-3 flex items-center justify-between">
      <h2 class="card-title mb-0">유형별 분해</h2>
      <select v-model="by" class="field w-44" @change="load">
        <option v-for="b in BYS" :key="b.value" :value="b.value">{{ b.label }}</option>
      </select>
    </div>
    <p v-if="error" class="text-sm text-bad">{{ error }}</p>
    <div v-if="rows.length" class="mb-3 h-56">
      <BarChart :data="chartData" :options="chartOptions" />
    </div>
    <DataTable :columns="columns" :rows="rows" />
  </section>
</template>

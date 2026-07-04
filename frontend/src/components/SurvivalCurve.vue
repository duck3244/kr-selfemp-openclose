<script setup>
import { computed, ref, watch } from 'vue'
import { Line } from 'vue-chartjs'
import {
  CategoryScale,
  Chart,
  Legend,
  LinearScale,
  LineElement,
  PointElement,
  Tooltip,
} from 'chart.js'
import { api } from '@/api/client'

Chart.register(LineElement, PointElement, LinearScale, CategoryScale, Tooltip, Legend)

const props = defineProps({
  industries: { type: Array, default: () => [] },
})

const selected = ref('')
const survival3y = ref(null)
const points = ref([])
const error = ref('')

const chartData = computed(() => ({
  labels: points.value.map((p) => p.t_months.toFixed(0)),
  datasets: [
    {
      label: '생존확률',
      data: points.value.map((p) => p.survival),
      borderColor: '#4da3ff',
      backgroundColor: 'transparent',
      stepped: true,
      pointRadius: 0,
      borderWidth: 2,
    },
  ],
}))

const chartOptions = {
  responsive: true,
  maintainAspectRatio: false,
  plugins: { legend: { display: false } },
  scales: {
    y: { min: 0, max: 1, ticks: { color: '#8b97a7' }, grid: { color: '#30363d' } },
    x: { ticks: { color: '#8b97a7', maxTicksLimit: 8 }, grid: { color: '#30363d' } },
  },
}

async function load() {
  if (!selected.value) return
  error.value = ''
  try {
    const data = await api.survival(selected.value)
    survival3y.value = data.survival_3y
    points.value = data.points
  } catch (e) {
    error.value = e.message
  }
}

// 업종 목록이 도착하면 첫 업종 자동 선택.
watch(
  () => props.industries,
  (list) => {
    if (list.length && !selected.value) {
      selected.value = list[0]
      load()
    }
  },
  { immediate: true },
)
</script>

<template>
  <section class="card">
    <div class="mb-3 flex items-center justify-between">
      <h2 class="card-title mb-0">생존곡선 (Kaplan–Meier)</h2>
      <select v-model="selected" class="field w-40" @change="load">
        <option v-for="i in industries" :key="i" :value="i">{{ i }}</option>
      </select>
    </div>
    <p v-if="survival3y !== null" class="mb-2 text-sm text-muted">
      3년 생존율: <span class="text-gray-100">{{ (survival3y * 100).toFixed(1) }}%</span>
    </p>
    <p v-if="error" class="text-sm text-bad">{{ error }}</p>
    <div class="h-56">
      <Line v-if="points.length" :data="chartData" :options="chartOptions" />
    </div>
  </section>
</template>

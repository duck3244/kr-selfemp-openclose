<script setup>
// 막대 차트 공용 래퍼 — Top10(가로 단일)·유형분해(세로 그룹) 모두 사용.
// 부모가 chart.js data/options를 구성해 전달한다(SurvivalCurve와 동일 패턴).
import { Bar } from 'vue-chartjs'
import {
  BarElement,
  CategoryScale,
  Chart,
  Legend,
  LinearScale,
  Tooltip,
} from 'chart.js'

Chart.register(BarElement, CategoryScale, LinearScale, Tooltip, Legend)

defineProps({
  data: { type: Object, required: true },
  options: { type: Object, default: () => ({}) },
})
</script>

<template>
  <Bar :data="data" :options="options" />
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { api } from '@/api/client'
import TopIndustries from './components/TopIndustries.vue'
import SurvivalCurve from './components/SurvivalCurve.vue'
import TypologyTable from './components/TypologyTable.vue'
import PredictForm from './components/PredictForm.vue'
import ModelCompare from './components/ModelCompare.vue'

const industries = ref([])
const health = ref(null)
const healthError = ref(false)

onMounted(async () => {
  try {
    health.value = await api.health()
  } catch {
    healthError.value = true
  }
  try {
    industries.value = await api.industries()
  } catch {
    /* 업종 목록 실패 시 하위 컴포넌트가 각자 에러 표시 */
  }
})
</script>

<template>
  <div class="mx-auto max-w-6xl p-4 sm:p-6">
    <header class="mb-5 flex flex-wrap items-baseline gap-x-3 gap-y-1">
      <h1 class="text-xl font-bold text-gray-100">자영업 창업·폐업 분석</h1>
      <span v-if="health" class="text-sm text-muted">
        · {{ health.n_stores.toLocaleString() }}개 점포 · {{ health.classifier_backend }}
      </span>
      <span v-else-if="healthError" class="text-sm text-bad">· API 연결 실패</span>
    </header>

    <main class="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <TopIndustries />
      <SurvivalCurve :industries="industries" />
      <TypologyTable />
      <PredictForm :industries="industries" />
      <div class="lg:col-span-2"><ModelCompare /></div>
    </main>

    <footer class="mt-6 text-center text-xs text-muted">
      Vue 3 + Vite + Tailwind · FastAPI 동일 오리진 · 단일 사용자 MVP
    </footer>
  </div>
</template>

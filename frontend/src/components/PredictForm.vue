<script setup>
import { reactive, ref, watch } from 'vue'
import { api } from '@/api/client'

const props = defineProps({
  industries: { type: Array, default: () => [] },
})

// 백엔드 /predict/closure 요청 스키마와 1:1 대응.
const form = reactive({
  industry: '',
  region: '강남구',
  is_franchise: false,
  rent: 250,
  loan_rate: 4.5,
  labor_cost: 220,
  local_population: 120,
  income_per_capita: 350,
  competitor_count: 12,
})

const NUM_FIELDS = [
  { key: 'rent', label: '임대료(만원)' },
  { key: 'loan_rate', label: '대출금리(%)' },
  { key: 'labor_cost', label: '인건비(만원)' },
  { key: 'local_population', label: '지역인구(천명)' },
  { key: 'income_per_capita', label: '1인소득(만원)' },
  { key: 'competitor_count', label: '경쟁점포수' },
]

const result = ref(null)
const error = ref('')
const loading = ref(false)

const VS_LABEL = {
  above: '업종평균 ↑ 위험',
  below: '업종평균 ↓ 안전',
  near: '업종평균 수준',
}
const badgeClass = (level) =>
  ({ low: 'bg-good text-ink', medium: 'bg-warn text-ink', high: 'bg-bad text-ink' })[level] ||
  'bg-line'

async function submit() {
  loading.value = true
  error.value = ''
  result.value = null
  try {
    result.value = await api.predict({
      ...form,
      competitor_count: parseInt(form.competitor_count, 10),
    })
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

watch(
  () => props.industries,
  (list) => {
    if (list.length && !form.industry) form.industry = list[0]
  },
  { immediate: true },
)
</script>

<template>
  <section class="card">
    <h2 class="card-title">폐업 예측</h2>
    <div class="grid grid-cols-2 gap-2">
      <label class="text-xs text-muted">
        업종
        <select v-model="form.industry" class="field mt-1">
          <option v-for="i in industries" :key="i" :value="i">{{ i }}</option>
        </select>
      </label>
      <label class="text-xs text-muted">
        지역
        <input v-model="form.region" class="field mt-1" />
      </label>
      <label class="col-span-2 flex items-center gap-2 text-xs text-muted">
        <input v-model="form.is_franchise" type="checkbox" class="accent-accent" />
        프랜차이즈
      </label>
      <label v-for="f in NUM_FIELDS" :key="f.key" class="text-xs text-muted">
        {{ f.label }}
        <input v-model.number="form[f.key]" type="number" step="any" class="field mt-1" />
      </label>
    </div>
    <button class="btn mt-3 w-full" :disabled="loading" @click="submit">
      {{ loading ? '예측 중…' : '폐업확률 예측' }}
    </button>

    <p v-if="error" class="mt-3 text-sm text-bad">{{ error }}</p>
    <div v-if="result" class="mt-3 rounded-lg border border-line bg-ink p-3">
      <div class="text-lg font-semibold">
        폐업확률 {{ (result.closure_probability * 100).toFixed(1) }}%
        <span class="badge ml-1" :class="badgeClass(result.risk_level)">
          {{ result.risk_level }}
        </span>
      </div>
      <div class="mt-1 text-xs text-muted">
        {{ VS_LABEL[result.vs_industry] || '' }} · 업종 3년생존율
        {{ (result.industry_survival_3y * 100).toFixed(1) }}% · {{ result.backend }}
      </div>
    </div>
  </section>
</template>

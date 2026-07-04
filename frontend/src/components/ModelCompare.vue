<script setup>
import { onMounted, ref } from 'vue'
import { api } from '@/api/client'
import DataTable from './DataTable.vue'

const columns = [
  { key: 'model', label: '모델' },
  { key: 'roc_auc', label: 'ROC-AUC' },
  { key: 'pr_auc', label: 'PR-AUC' },
]
const rows = ref([])
const loading = ref(true)
const error = ref('')

onMounted(async () => {
  try {
    rows.value = await api.compare()
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <section class="card">
    <h2 class="card-title">모델 비교 (Cox vs GBM vs LSTM)</h2>
    <p v-if="loading" class="text-sm text-muted">계산 중… (최초 1회 학습)</p>
    <p v-else-if="error" class="text-sm text-bad">{{ error }}</p>
    <DataTable v-else :columns="columns" :rows="rows" />
  </section>
</template>

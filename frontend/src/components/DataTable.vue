<script setup>
defineProps({
  columns: { type: Array, required: true }, // [{ key, label }]
  rows: { type: Array, default: () => [] },
})
const fmt = (v) =>
  typeof v === 'number'
    ? Number.isInteger(v)
      ? v.toLocaleString()
      : v.toFixed(4)
    : (v ?? '')
</script>

<template>
  <div class="overflow-x-auto">
    <table class="w-full border-collapse text-sm">
      <thead>
        <tr>
          <th v-for="c in columns" :key="c.key" class="th">{{ c.label }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(r, i) in rows" :key="i">
          <td v-for="c in columns" :key="c.key" class="td">{{ fmt(r[c.key]) }}</td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="columns.length" class="td text-muted">데이터 없음</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

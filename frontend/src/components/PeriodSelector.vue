<template>
  <nav class="periods">
    <button
      v-for="p in PERIODS"
      :key="p.value"
      :class="{ active: modelValue === p.value }"
      @click="$emit('update:modelValue', p.value)"
    >
      {{ p.label }}
    </button>
  </nav>
</template>

<script setup lang="ts">
import { PERIODS } from '../types'
import type { Period } from '../types'

defineProps<{ modelValue: Period }>()
defineEmits<{ (e: 'update:modelValue', v: Period): void }>()
</script>

<style scoped>
.periods {
  display: flex;
  gap: 4px;
}
</style>
<style scoped>
.periods { gap: 1px; align-items: center; }.periods button { padding: 8px 6px; border: 0; background: transparent; font-size: 12px; white-space: nowrap; }.periods button.active { color: #82a7ff; background: #2962ff20; }.periods button:hover { background: #2a2e39; }
@media(max-width: 1100px) { .periods button { padding: 8px 4px; font-size: 11px; } }
</style>

<script setup lang="ts">
import { computed } from "vue";
import { formatNumber } from "../labels";

const props = defineProps<{ processed: number; total: number | null }>();

const percent = computed(() => {
  if (!props.total) {
    return 0;
  }
  return Math.min(100, Math.round((props.processed / props.total) * 1000) / 10);
});
</script>

<template>
  <div class="progress">
    <div class="progress-label">
      <span>{{ formatNumber(processed) }} / {{ total === null ? "—" : formatNumber(total) }}</span>
      <span>{{ percent }}%</span>
    </div>
    <div class="progress-track"><div class="progress-value" :style="{ width: `${percent}%` }"></div></div>
  </div>
</template>

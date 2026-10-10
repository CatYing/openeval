<script setup lang="ts">
export interface SummaryCard {
  label: string;
  value: string;
  note: string;
}

defineProps<{ cards: SummaryCard[] }>();
</script>

<template>
  <section class="grid four" aria-label="概况">
    <article v-for="card in cards" :key="card.label" class="card metric">
      <span class="metric-label">{{ card.label }}</span>
      <strong class="metric-value">{{ card.value }}</strong>
      <span class="metric-note">{{ card.note }}</span>
    </article>
  </section>
</template>

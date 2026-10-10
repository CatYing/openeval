<script setup lang="ts">
import { computed, ref } from "vue";
import type { BenchmarkCatalogItem } from "../api/types";
import { DATASET_STATUS_LABELS, formatNumber } from "../labels";
import RequirementBadges from "./RequirementBadges.vue";
import StatusBadge from "./StatusBadge.vue";

const props = defineProps<{ items: BenchmarkCatalogItem[]; selected: string | null }>();
const emit = defineEmits<{ select: [benchmarkName: string] }>();

const query = ref("");

const filtered = computed(() => {
  const needle = query.value.trim().toLowerCase();
  if (!needle) {
    return props.items;
  }
  return props.items.filter(
    (item) =>
      item.benchmark_name.toLowerCase().includes(needle) ||
      item.pretty_name.toLowerCase().includes(needle) ||
      item.tags.some((tag) => tag.toLowerCase().includes(needle)),
  );
});
</script>

<template>
  <div class="catalog-picker">
    <input v-model="query" type="search" aria-label="搜索 benchmark" placeholder="搜索 benchmark 名称或标签" />
    <div class="catalog-list" role="listbox" aria-label="EvalScope benchmark 列表">
      <button
        v-for="item in filtered"
        :key="item.benchmark_name"
        type="button"
        role="option"
        class="catalog-item"
        :class="{ active: item.benchmark_name === selected, disabled: !item.snapshot_compatible }"
        :aria-selected="item.benchmark_name === selected"
        :disabled="!item.snapshot_compatible"
        :title="item.disabled_reason ?? ''"
        @click="emit('select', item.benchmark_name)"
      >
        <span class="catalog-item-title">
          <strong>{{ item.pretty_name }}</strong>
          <span class="muted">{{ item.benchmark_name }} · {{ formatNumber(item.sample_count) }} 样本</span>
          <span v-if="item.disabled_reason" class="muted catalog-item-reason">{{ item.disabled_reason }}</span>
        </span>
        <span class="catalog-item-meta">
          <RequirementBadges
            :scoring-policy="item.scoring_policy"
            :sandbox-mode="item.sandbox_mode"
            :pip-requirements="item.pip_requirements"
            :snapshot-compatible="item.snapshot_compatible"
            compact
          />
          <StatusBadge
            v-if="item.dataset"
            :label="DATASET_STATUS_LABELS[item.dataset.status].label"
            :tone="DATASET_STATUS_LABELS[item.dataset.status].tone"
          />
        </span>
      </button>
      <p v-if="filtered.length === 0" class="muted">没有匹配的 benchmark</p>
    </div>
  </div>
</template>

<style scoped>
.catalog-picker {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.catalog-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  max-height: 520px;
  overflow-y: auto;
  padding-right: 4px;
}
.catalog-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  width: 100%;
  padding: 10px 12px;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--surface);
  color: var(--text);
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.catalog-item:hover:not(:disabled) {
  border-color: var(--primary);
}
.catalog-item.active {
  border-color: var(--primary);
  background: var(--primary-soft);
}
.catalog-item:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}
.catalog-item-title {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.catalog-item-reason {
  font-size: 12px;
}
.catalog-item-meta {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 6px;
  flex-shrink: 0;
  max-width: 45%;
}
</style>

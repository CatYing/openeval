<script setup lang="ts">
import { computed, ref } from "vue";
import type { BenchmarkCatalogItem } from "../api/types";
import { DATASET_STATUS_LABELS, formatNumber } from "../labels";
import RequirementBadges from "./RequirementBadges.vue";
import StatusBadge from "./StatusBadge.vue";

const props = defineProps<{ items: BenchmarkCatalogItem[]; selected: string | null }>();
const emit = defineEmits<{ select: [benchmarkName: string]; batch: [benchmarkNames: string[]] }>();

const query = ref("");
const statusFilter = ref("");
const checked = ref<Set<string>>(new Set());

function matchesStatus(item: BenchmarkCatalogItem): boolean {
  switch (statusFilter.value) {
    case "not_imported":
      return item.snapshot_compatible && !item.dataset;
    case "ready":
      return item.dataset?.status === "ready";
    case "importing":
      return item.dataset?.status === "importing";
    case "failed":
      return item.dataset?.status === "failed";
    case "incompatible":
      return !item.snapshot_compatible;
    default:
      return true;
  }
}

const filtered = computed(() => {
  const needle = query.value.trim().toLowerCase();
  return props.items.filter(
    (item) =>
      matchesStatus(item) &&
      (!needle ||
        item.benchmark_name.toLowerCase().includes(needle) ||
        item.pretty_name.toLowerCase().includes(needle) ||
        item.tags.some((tag) => tag.toLowerCase().includes(needle))),
  );
});

// 引入中的评估集不能再次发起引入（后端限制同一数据集同时只有一个引入任务）
function batchDisabled(item: BenchmarkCatalogItem): boolean {
  return !item.snapshot_compatible || item.dataset?.status === "importing";
}

function checkboxTitle(item: BenchmarkCatalogItem): string {
  if (!item.snapshot_compatible) {
    return item.disabled_reason ?? "不支持快照方式引入";
  }
  if (item.dataset?.status === "importing") {
    return "已有进行中的引入任务";
  }
  return "";
}

function toggleChecked(item: BenchmarkCatalogItem): void {
  const next = new Set(checked.value);
  if (next.has(item.benchmark_name)) {
    next.delete(item.benchmark_name);
  } else {
    next.add(item.benchmark_name);
  }
  checked.value = next;
}

// 全选只作用于当前搜索与筛选结果里可勾选的项
const checkableFiltered = computed(() => filtered.value.filter((item) => !batchDisabled(item)));
const allVisibleChecked = computed(
  () => checkableFiltered.value.length > 0 && checkableFiltered.value.every((item) => checked.value.has(item.benchmark_name)),
);
const someVisibleChecked = computed(() => checkableFiltered.value.some((item) => checked.value.has(item.benchmark_name)));

function toggleAllVisible(): void {
  const next = new Set(checked.value);
  if (allVisibleChecked.value) {
    for (const item of checkableFiltered.value) {
      next.delete(item.benchmark_name);
    }
  } else {
    for (const item of checkableFiltered.value) {
      next.add(item.benchmark_name);
    }
  }
  checked.value = next;
}

function emitBatch(): void {
  const names = [...checked.value];
  checked.value = new Set();
  emit("batch", names);
}
</script>

<template>
  <div class="catalog-picker">
    <div class="catalog-toolbar">
      <input v-model="query" type="search" aria-label="搜索 benchmark" placeholder="搜索 benchmark 名称或标签" />
      <select v-model="statusFilter" aria-label="引入状态">
        <option value="">全部状态</option>
        <option value="not_imported">未引入</option>
        <option value="ready">已引入</option>
        <option value="importing">引入中</option>
        <option value="failed">引入失败</option>
        <option value="incompatible">不支持快照引入</option>
      </select>
      <label class="catalog-select-all" title="勾选当前搜索与筛选结果中可引入的全部 benchmark">
        <input
          type="checkbox"
          aria-label="全选当前列表"
          :checked="allVisibleChecked"
          :indeterminate.prop="someVisibleChecked && !allVisibleChecked"
          :disabled="checkableFiltered.length === 0"
          @change="toggleAllVisible"
        />
        全选
      </label>
    </div>
    <div v-if="checked.size > 0" class="catalog-batch">
      <span>已选 {{ checked.size }} 个</span>
      <div class="inline-actions">
        <button class="button small" type="button" @click="checked = new Set()">清除选择</button>
        <button class="button small primary" type="button" @click="emitBatch">批量引入</button>
      </div>
    </div>
    <div class="catalog-list" aria-label="EvalScope benchmark 列表">
      <div
        v-for="item in filtered"
        :key="item.benchmark_name"
        class="catalog-item-row"
        :class="{ disabled: batchDisabled(item) }"
      >
        <input
          type="checkbox"
          :checked="checked.has(item.benchmark_name)"
          :disabled="batchDisabled(item)"
          :title="checkboxTitle(item)"
          :aria-label="`选择 ${item.pretty_name}`"
          @change="toggleChecked(item)"
        />
        <button
          type="button"
          class="catalog-item"
          :class="{ active: item.benchmark_name === selected }"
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
      </div>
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
.catalog-toolbar {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 150px auto;
  gap: 8px;
  align-items: center;
}
.catalog-select-all {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--blue-gray);
  font-weight: 600;
  white-space: nowrap;
  cursor: pointer;
}
.catalog-select-all input {
  width: 16px;
  min-height: 16px;
  margin: 0;
}
.catalog-batch {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 8px 12px;
  color: #1849a9;
  background: var(--primary-soft);
  border: 1px solid #bfdbfe;
  border-radius: 8px;
  font-weight: 650;
}
.catalog-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  max-height: 520px;
  overflow-y: auto;
  padding-right: 4px;
}
.catalog-item-row {
  display: flex;
  align-items: center;
  gap: 8px;
}
.catalog-item-row > input[type="checkbox"] {
  width: 16px;
  min-height: 16px;
  margin: 0;
  flex-shrink: 0;
}
.catalog-item-row.disabled {
  opacity: 0.55;
}
.catalog-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex: 1;
  min-width: 0;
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

<script setup lang="ts">
import { computed, ref, toRef, watch } from "vue";
import type { DatasetSummary } from "../api/types";
import { useDatasetFilters } from "../composables/useDatasetFilters";
import DatasetFilterBar from "./DatasetFilterBar.vue";
import StatusBadge from "./StatusBadge.vue";
import TagList from "./TagList.vue";
import { DATASET_STATUS_LABELS, formatNumber, metricNames, subjectLabel } from "../labels";

const PAGE_SIZE = 30;

// includeFailed：成绩录入不需要跑数据，引入失败的评估集也可以选；评估任务只允许已引入的
const props = defineProps<{ datasets: DatasetSummary[]; selectedIds: string[]; includeFailed?: boolean }>();
const emit = defineEmits<{ add: [datasets: DatasetSummary[]]; close: [] }>();

const {
  query,
  tag,
  subject,
  primary,
  secondary,
  filtered,
  tagOptions,
  subjectOptions,
  primaryOptions,
  secondaryOptions,
  hasActiveFilters,
  resetFilters,
} = useDatasetFilters(toRef(props, "datasets"));

const checked = ref<Set<string>>(new Set());
const error = ref<string | null>(null);

const page = ref(1);
const pageCount = computed(() => Math.max(1, Math.ceil(filtered.value.length / PAGE_SIZE)));
const pageItems = computed(() => filtered.value.slice((page.value - 1) * PAGE_SIZE, page.value * PAGE_SIZE));

watch([query, tag, subject, primary, secondary], () => {
  page.value = 1;
});
// 筛选后结果变少时收敛到最后一页
watch(pageCount, (count) => {
  if (page.value > count) {
    page.value = count;
  }
});

function toggle(id: string, on: boolean): void {
  const next = new Set(checked.value);
  if (on) {
    next.add(id);
  } else {
    next.delete(id);
  }
  checked.value = next;
}

function confirm(): void {
  const picked = props.datasets.filter((dataset) => checked.value.has(dataset.id));
  if (picked.length === 0) {
    error.value = "请选择至少一个评估集。";
    return;
  }
  error.value = null;
  checked.value = new Set();
  emit("add", picked);
}
</script>

<template>
  <section class="section card card-body" aria-label="添加评估集">
    <div class="section-head">
      <div>
        <h2>
          添加评估集
          <span class="result-count">{{ filtered.length }} 个结果</span>
        </h2>
        <p>{{ includeFailed ? "显示已引入与引入失败的评估集，引入中的不显示。" : "只显示已经成功引入的评估集。" }}</p>
      </div>
    </div>
    <DatasetFilterBar
      v-model:query="query"
      v-model:subject="subject"
      v-model:primary="primary"
      v-model:secondary="secondary"
      v-model:tag="tag"
      :subject-options="subjectOptions"
      :primary-options="primaryOptions"
      :secondary-options="secondaryOptions"
      :tag-options="tagOptions"
      :has-active-filters="hasActiveFilters"
      @reset="resetFilters"
    />
    <div class="grid two picker-grid">
      <label
        v-for="dataset in pageItems"
        :key="dataset.id"
        class="choice picker-item"
        :class="{ disabled: selectedIds.includes(dataset.id) }"
      >
        <input
          type="checkbox"
          :disabled="selectedIds.includes(dataset.id)"
          :checked="selectedIds.includes(dataset.id) || checked.has(dataset.id)"
          @change="toggle(dataset.id, ($event.target as HTMLInputElement).checked)"
        />
        <span class="picker-body">
          <span class="picker-title">
            <strong>{{ dataset.pretty_name }}</strong>
            <span v-if="dataset.category" class="subject-badge">{{ subjectLabel(dataset.category) }}</span>
            <span v-if="dataset.primary" class="capability-badge">{{ dataset.primary }}</span>
            <StatusBadge
              v-if="includeFailed && dataset.status === 'failed'"
              :label="DATASET_STATUS_LABELS.failed.label"
              :tone="DATASET_STATUS_LABELS.failed.tone"
            />
          </span>
          <span class="table-subtitle">
            {{ dataset.benchmark_name }} · {{ formatNumber(dataset.sample_count) }} 样本 ·
            {{ metricNames(dataset.metric_list).join(", ") }}
          </span>
          <TagList :tags="dataset.tags" class="picker-tags" />
        </span>
      </label>
      <p v-if="filtered.length === 0" class="muted">没有匹配的评估集。</p>
    </div>
    <div v-if="pageCount > 1" class="pagination">
      <span>第 {{ page }} / {{ pageCount }} 页</span>
      <div class="pagination-buttons">
        <button class="button small" type="button" :disabled="page <= 1" @click="page -= 1">上一页</button>
        <button
          v-for="n in pageCount"
          :key="n"
          class="button small"
          type="button"
          :aria-current="n === page ? 'page' : undefined"
          @click="page = n"
        >
          {{ n }}
        </button>
        <button class="button small" type="button" :disabled="page >= pageCount" @click="page += 1">下一页</button>
      </div>
    </div>
    <p v-if="error" class="notice warning" role="alert" style="margin-top: 12px">{{ error }}</p>
    <div class="footer-actions">
      <span class="muted">已勾选 {{ checked.size }} 个</span>
      <span style="flex: 1"></span>
      <button class="button" type="button" @click="emit('close')">返回</button>
      <button class="button primary" type="button" @click="confirm">加入已选列表</button>
    </div>
  </section>
</template>

<style scoped>
.picker-grid {
  margin-top: 14px;
}
.picker-item {
  align-items: flex-start;
  padding: 10px 12px;
  border: 1px solid var(--border);
  border-radius: 10px;
}
.picker-item.disabled {
  opacity: 0.6;
}
.picker-body {
  display: grid;
  gap: 4px;
  min-width: 0;
}
.picker-title {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.picker-tags {
  margin-top: 2px;
}
.picker-tags :deep(.tag) {
  min-height: 22px;
  padding: 2px 8px;
  font-size: 11px;
}
</style>

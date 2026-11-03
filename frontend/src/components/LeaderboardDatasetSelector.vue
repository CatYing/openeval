<script setup lang="ts">
import { computed, toRef } from "vue";
import type { DatasetSummary } from "../api/types";
import { useDatasetFilters } from "../composables/useDatasetFilters";
import DatasetFilterBar from "./DatasetFilterBar.vue";
import StatusBadge from "./StatusBadge.vue";
import TagList from "./TagList.vue";
import { DATASET_STATUS_LABELS, formatNumber, metricNames, subjectLabel } from "../labels";

// includeFailed：榜单不需要跑数据，引入失败的评估集也可以选
const props = defineProps<{ datasets: DatasetSummary[]; modelValue: string[]; includeFailed?: boolean }>();
const emit = defineEmits<{ "update:modelValue": [value: string[]] }>();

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

const selected = computed(() =>
  props.modelValue
    .map((id) => props.datasets.find((dataset) => dataset.id === id))
    .filter((dataset): dataset is DatasetSummary => dataset !== undefined),
);

function toggle(id: string, on: boolean): void {
  if (on && !props.modelValue.includes(id)) {
    emit("update:modelValue", [...props.modelValue, id]);
  } else if (!on) {
    emit("update:modelValue", props.modelValue.filter((item) => item !== id));
  }
}

function metricLabel(dataset: DatasetSummary): string {
  return dataset.primary_metric ?? metricNames(dataset.metric_list)[0] ?? "得分";
}
</script>

<template>
  <div class="grid two selector-layout">
    <div class="card">
      <div class="form-section">
        <h2>已选择评估集</h2>
        <p>已选择 {{ selected.length }} 个评估集，排名表按这里的顺序显示各列。</p>
        <p v-if="selected.length === 0" class="muted" data-empty-selection>还没有选择评估集，请在右侧勾选。</p>
        <div v-for="dataset in selected" :key="dataset.id" class="selected-row" data-selected-item>
          <div>
            <strong>{{ dataset.pretty_name }}</strong>
            <span class="table-subtitle">{{ dataset.benchmark_name }} · {{ formatNumber(dataset.sample_count) }} 样本</span>
          </div>
          <span class="status success">{{ metricLabel(dataset) }}</span>
          <span class="muted">{{ dataset.tags.length ? dataset.tags.join(", ") : "无标签" }}</span>
          <button class="button small" type="button" @click="toggle(dataset.id, false)">移除</button>
        </div>
      </div>
    </div>
    <div class="card">
      <div class="form-section">
        <h2>
          选择评估集
          <span class="result-count">{{ filtered.length }} 个结果</span>
        </h2>
        <p>{{ includeFailed ? "显示已引入与引入失败的评估集，引入中的不显示，勾选后加入左侧列表。" : "只显示已经引入完成的评估集，勾选后加入左侧列表。" }}</p>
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
      </div>
      <div class="form-section candidate-list">
        <label v-for="dataset in filtered" :key="dataset.id" class="choice candidate">
          <input type="checkbox" :checked="modelValue.includes(dataset.id)" @change="toggle(dataset.id, ($event.target as HTMLInputElement).checked)" />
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
              {{ dataset.benchmark_name }} · {{ formatNumber(dataset.sample_count) }} 样本 · {{ metricLabel(dataset) }}
            </span>
            <TagList :tags="dataset.tags" class="picker-tags" />
          </span>
        </label>
        <p v-if="filtered.length === 0" class="muted">没有匹配的评估集。</p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.selector-layout {
  align-items: start;
}
/* 半宽卡片里放不下全局 selected-row 的最小列宽，这里允许各列收缩 */
.selected-row {
  grid-template-columns: minmax(0, 1.4fr) auto minmax(0, 1fr) auto;
}
.selected-row > * {
  min-width: 0;
  overflow-wrap: anywhere;
}
.selected-row + .selected-row {
  margin-top: 10px;
}
.candidate-list {
  display: grid;
  gap: 8px;
  max-height: 520px;
  overflow-y: auto;
}
.candidate {
  align-items: flex-start;
  padding: 10px 12px;
  border: 1px solid var(--border);
  border-radius: 10px;
}
.candidate input {
  margin-top: 4px;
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

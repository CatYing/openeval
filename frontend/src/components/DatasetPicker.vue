<script setup lang="ts">
import { computed, ref } from "vue";
import type { DatasetSummary } from "../api/types";
import { formatNumber, metricNames } from "../labels";

const props = defineProps<{ datasets: DatasetSummary[]; selectedIds: string[] }>();
const emit = defineEmits<{ add: [datasets: DatasetSummary[]]; close: [] }>();

const query = ref("");
const checked = ref<Set<string>>(new Set());
const error = ref<string | null>(null);

const filtered = computed(() => {
  const needle = query.value.trim().toLowerCase();
  if (!needle) {
    return props.datasets;
  }
  return props.datasets.filter(
    (dataset) =>
      dataset.pretty_name.toLowerCase().includes(needle) ||
      dataset.benchmark_name.toLowerCase().includes(needle) ||
      dataset.tags.some((tag) => tag.toLowerCase().includes(needle)),
  );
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
        <h2>添加评估集</h2>
        <p>只显示已经成功引入的评估集。</p>
      </div>
      <input v-model="query" type="search" aria-label="搜索评估集" placeholder="搜索评估集名称或 Tag" style="width: 240px" />
    </div>
    <div class="grid two picker-grid">
      <label v-for="dataset in filtered" :key="dataset.id" class="choice picker-item" :class="{ disabled: selectedIds.includes(dataset.id) }">
        <input
          type="checkbox"
          :disabled="selectedIds.includes(dataset.id)"
          :checked="selectedIds.includes(dataset.id) || checked.has(dataset.id)"
          @change="toggle(dataset.id, ($event.target as HTMLInputElement).checked)"
        />
        <span>
          <strong>{{ dataset.pretty_name }}</strong>
          <span class="table-subtitle">
            {{ dataset.benchmark_name }} · {{ formatNumber(dataset.sample_count) }} 样本 ·
            {{ metricNames(dataset.metric_list).join(", ") }}
          </span>
        </span>
      </label>
      <p v-if="filtered.length === 0" class="muted">没有匹配的评估集。</p>
    </div>
    <p v-if="error" class="notice warning" role="alert" style="margin-top: 12px">{{ error }}</p>
    <div class="footer-actions">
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
</style>

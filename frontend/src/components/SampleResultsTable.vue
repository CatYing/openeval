<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { evaluationsApi } from "../api/evaluations";
import type { SampleResultPage } from "../api/evaluation-types";
import { SAMPLE_RESULT_LABELS, cellText, formatNumber } from "../labels";
import StatusBadge from "./StatusBadge.vue";

const props = defineProps<{ runId: string }>();

const page = ref<SampleResultPage | null>(null);
const status = ref("");
const query = ref("");
const pageNumber = ref(1);
const error = ref<string | null>(null);
const pageSize = 20;

async function load(): Promise<void> {
  try {
    page.value = await evaluationsApi.samples(props.runId, {
      status: status.value,
      query: query.value,
      page: pageNumber.value,
      page_size: pageSize,
    });
    error.value = null;
  } catch (exc) {
    error.value = exc instanceof Error ? exc.message : String(exc);
  }
}

onMounted(load);
watch(() => props.runId, () => {
  pageNumber.value = 1;
  void load();
});
watch([status], () => {
  pageNumber.value = 1;
  void load();
});
let debounce: ReturnType<typeof setTimeout> | null = null;
watch(query, () => {
  if (debounce) {
    clearTimeout(debounce);
  }
  debounce = setTimeout(() => {
    pageNumber.value = 1;
    void load();
  }, 300);
});
watch(pageNumber, load);

const rangeText = computed(() => {
  if (!page.value || page.value.total_items === 0) {
    return "没有样本";
  }
  const start = (page.value.page - 1) * page.value.page_size + 1;
  const end = Math.min(page.value.total_items, page.value.page * page.value.page_size);
  return `第 ${start}–${end} 项，共 ${formatNumber(page.value.total_items)} 项`;
});

const pageNumbers = computed(() => {
  if (!page.value) {
    return [];
  }
  const total = page.value.total_pages;
  const current = page.value.page;
  const start = Math.max(1, current - 2);
  const end = Math.min(total, start + 4);
  const numbers = [];
  for (let value = start; value <= end; value += 1) {
    numbers.push(value);
  }
  return numbers;
});

function isLong(value: unknown): boolean {
  const text = cellText(value);
  return text.length > 120 || text.includes("\n");
}
</script>

<template>
  <div>
    <div class="toolbar" style="grid-template-columns: 180px minmax(220px, 1fr)">
      <select v-model="status" aria-label="样本状态">
        <option value="">全部状态</option>
        <option value="passed">通过</option>
        <option value="partial">未通过</option>
        <option value="failed">失败</option>
      </select>
      <input v-model="query" type="search" aria-label="搜索样本" placeholder="搜索题目、参考答案或模型输出" />
    </div>
    <p v-if="page" class="muted" style="margin: 0 0 10px">
      通过 {{ page.counts.passed }} · 未通过 {{ page.counts.partial }} · 失败 {{ page.counts.failed }}
    </p>
    <p v-if="error" class="notice warning">{{ error }}</p>
    <div class="table-wrap" tabindex="0" aria-label="逐样本结果">
      <table>
        <thead>
          <tr>
            <th>样本</th>
            <th>题目</th>
            <th>参考答案</th>
            <th>模型输出</th>
            <th>提取答案</th>
            <th>得分</th>
            <th>状态</th>
            <th>耗时</th>
          </tr>
        </thead>
        <tbody>
          <tr v-if="!page || page.items.length === 0">
            <td colspan="8" class="muted">暂无样本结果</td>
          </tr>
          <tr v-for="item in page?.items ?? []" :key="`${item.subset}-${item.sample_index}`">
            <td>{{ item.subset }} #{{ item.sample_index }}</td>
            <td :class="{ truncate: !isLong(item.input_text) }">
              <details v-if="isLong(item.input_text)">
                <summary class="text-link">展开题目</summary>
                <pre>{{ item.input_text }}</pre>
              </details>
              <template v-else>{{ item.input_text }}</template>
            </td>
            <td class="truncate">{{ cellText(item.target) }}</td>
            <td :class="{ truncate: !isLong(item.prediction) }">
              <details v-if="isLong(item.prediction)">
                <summary class="text-link">展开输出</summary>
                <pre>{{ cellText(item.prediction) }}</pre>
              </details>
              <template v-else>{{ cellText(item.prediction) }}</template>
            </td>
            <td class="truncate">{{ cellText(item.extracted_prediction) }}</td>
            <td>{{ item.score === null ? "—" : (item.score * 100).toFixed(2) }}</td>
            <td>
              <StatusBadge :label="SAMPLE_RESULT_LABELS[item.result].label" :tone="SAMPLE_RESULT_LABELS[item.result].tone" />
              <span v-if="item.result === 'failed'" class="table-subtitle">{{ item.status }}</span>
            </td>
            <td>{{ item.latency_seconds === null ? "—" : `${item.latency_seconds.toFixed(1)} 秒` }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div v-if="page" class="pagination">
      <span>{{ rangeText }}</span>
      <div class="pagination-buttons">
        <button class="button small" type="button" :disabled="page.page <= 1" @click="pageNumber = page.page - 1">上一页</button>
        <button
          v-for="number in pageNumbers"
          :key="number"
          class="button small"
          type="button"
          :aria-current="number === page.page ? 'page' : undefined"
          @click="pageNumber = number"
        >
          {{ number }}
        </button>
        <button class="button small" type="button" :disabled="page.page >= page.total_pages" @click="pageNumber = page.page + 1">
          下一页
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
pre {
  max-width: 520px;
  white-space: pre-wrap;
  word-break: break-word;
}
</style>

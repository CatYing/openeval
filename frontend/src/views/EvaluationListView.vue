<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { ApiError } from "../api/client";
import { datasetsApi } from "../api/datasets";
import { evaluationsApi } from "../api/evaluations";
import type { EvaluationTaskItem, EvaluationTasksSummary, RetryRequest } from "../api/evaluation-types";
import type { DatasetSummary } from "../api/types";
import ConfirmActionPanel from "../components/ConfirmActionPanel.vue";
import ProgressBar from "../components/ProgressBar.vue";
import RetryPanel from "../components/RetryPanel.vue";
import ScoreValue from "../components/ScoreValue.vue";
import StatusBadge from "../components/StatusBadge.vue";
import SummaryCards from "../components/SummaryCards.vue";
import { usePolling } from "../composables/usePolling";
import { TASK_STATUS_LABELS, formatDateTime, formatNumber } from "../labels";

const items = ref<EvaluationTaskItem[]>([]);
const nextCursor = ref<string | null>(null);
const hasMore = ref(false);
const summary = ref<EvaluationTasksSummary | null>(null);
const datasets = ref<DatasetSummary[]>([]);
const query = ref("");
const status = ref("");
const datasetId = ref("");
const sort = ref("-created_at");
const loading = ref(false);
const error = ref<string | null>(null);
const pendingCancel = ref<EvaluationTaskItem | null>(null);
const pendingRetry = ref<EvaluationTaskItem | null>(null);
const actionBusy = ref(false);
const actionNotice = ref<string | null>(null);

async function load(reset: boolean): Promise<void> {
  loading.value = true;
  try {
    const page = await evaluationsApi.list({
      query: query.value,
      status: status.value,
      dataset_id: datasetId.value,
      sort: sort.value,
      cursor: reset ? null : nextCursor.value,
      limit: reset ? Math.max(20, Math.min(items.value.length, 100)) : 20,
    });
    items.value = reset ? page.items : [...items.value, ...page.items];
    nextCursor.value = page.next_cursor;
    hasMore.value = page.has_more;
    summary.value = await evaluationsApi.summary();
    error.value = null;
  } catch (exc) {
    error.value = exc instanceof Error ? exc.message : String(exc);
  } finally {
    loading.value = false;
  }
}

onMounted(async () => {
  datasets.value = (await datasetsApi.list({ limit: 100 })).items;
  await load(true);
});

let debounce: ReturnType<typeof setTimeout> | null = null;
watch(query, () => {
  if (debounce) {
    clearTimeout(debounce);
  }
  debounce = setTimeout(() => void load(true), 300);
});
watch([status, datasetId, sort], () => void load(true));

const active = computed(() => items.value.some((item) => item.status === "queued" || item.status === "running"));
usePolling(() => load(true), active);

const cards = computed(() => [
  { label: "运行中", value: String(summary.value?.running ?? 0), note: "正在执行的评估任务" },
  { label: "等待调度", value: String(summary.value?.queued ?? 0), note: "排队等待创建 Job" },
  { label: "今日成功", value: String(summary.value?.succeeded_today ?? 0), note: "全部子任务成功" },
  { label: "今日部分成功", value: String(summary.value?.partial_today ?? 0), note: "部分子任务失败或取消" },
]);

async function confirmCancel(): Promise<void> {
  if (!pendingCancel.value) {
    return;
  }
  actionBusy.value = true;
  try {
    await evaluationsApi.cancel(pendingCancel.value.id);
    actionNotice.value = `已取消 ${pendingCancel.value.name}。`;
    pendingCancel.value = null;
    await load(true);
  } catch (exc) {
    actionNotice.value = exc instanceof ApiError ? `操作失败：${exc.message}（${exc.code}）` : String(exc);
  } finally {
    actionBusy.value = false;
  }
}

async function confirmRetry(payload: RetryRequest): Promise<void> {
  if (!pendingRetry.value) {
    return;
  }
  actionBusy.value = true;
  try {
    await evaluationsApi.retry(pendingRetry.value.id, payload);
    actionNotice.value = `已为 ${pendingRetry.value.name} 创建重试 Attempt。`;
    pendingRetry.value = null;
    await load(true);
  } catch (exc) {
    actionNotice.value = exc instanceof ApiError ? `操作失败：${exc.message}（${exc.code}）` : String(exc);
  } finally {
    actionBusy.value = false;
  }
}
</script>

<template>
  <header class="page-head">
    <div>
      <h1>评估任务</h1>
      <p>查看所有任务、子任务状态、处理进度和得分。</p>
    </div>
    <RouterLink class="button primary" to="/evaluations/create">发起评估</RouterLink>
  </header>

  <SummaryCards :cards="cards" />

  <section class="toolbar" aria-label="筛选评估任务" style="margin-top: 18px">
    <input v-model="query" type="search" aria-label="搜索评估任务" placeholder="搜索任务名称、任务 ID 或模型 ID" />
    <select v-model="status" aria-label="状态">
      <option value="">全部状态</option>
      <option v-for="(item, key) in TASK_STATUS_LABELS" :key="key" :value="key">{{ item.label }}</option>
    </select>
    <select v-model="datasetId" aria-label="评估集">
      <option value="">全部评估集</option>
      <option v-for="dataset in datasets" :key="dataset.id" :value="dataset.id">{{ dataset.pretty_name }}</option>
    </select>
    <select v-model="sort" aria-label="排序">
      <option value="-created_at">创建时间从新到旧</option>
      <option value="-updated_at">更新时间从新到旧</option>
    </select>
  </section>

  <p v-if="error" class="notice warning">{{ error }}</p>

  <div class="table-wrap" tabindex="0" aria-label="评估任务列表">
    <table>
      <thead>
        <tr>
          <th>任务</th>
          <th>模型 ID</th>
          <th>评估集</th>
          <th>状态</th>
          <th>总体进度</th>
          <th>平均得分</th>
          <th>创建时间</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="!loading && items.length === 0">
          <td colspan="8" class="muted">还没有评估任务。</td>
        </tr>
        <tr v-for="item in items" :key="item.id">
          <td>
            <RouterLink class="table-title" :to="`/evaluations/${item.id}`">{{ item.name }}</RouterLink>
            <span class="table-subtitle">{{ item.id }}</span>
          </td>
          <td>{{ item.model_id }}</td>
          <td>
            <div class="dataset-list">
              <span v-for="run in item.runs" :key="run.id" class="dataset-chip">{{ run.dataset.pretty_name }}</span>
            </div>
          </td>
          <td>
            <StatusBadge :label="TASK_STATUS_LABELS[item.status].label" :tone="TASK_STATUS_LABELS[item.status].tone" />
            <span class="table-subtitle">{{ item.succeeded_run_count }} / {{ item.run_count }} 个子任务成功</span>
          </td>
          <td>
            <ProgressBar v-if="item.status === 'running' || item.status === 'queued'" :processed="item.sample_processed" :total="item.sample_total || null" />
            <template v-else>{{ formatNumber(item.sample_processed) }} / {{ formatNumber(item.sample_total) }}</template>
          </td>
          <td><ScoreValue :score="item.average_score" /></td>
          <td>{{ formatDateTime(item.created_at) }}</td>
          <td>
            <div class="inline-actions">
              <RouterLink class="button small" :to="`/evaluations/${item.id}`">查看详情</RouterLink>
              <button v-if="item.can_cancel" class="button small danger" type="button" @click="pendingCancel = item">取消</button>
              <button v-if="item.can_retry" class="button small" type="button" @click="pendingRetry = item">重试未成功项</button>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
  <div v-if="hasMore" class="footer-actions">
    <button class="button" type="button" :disabled="loading" @click="load(false)">加载更多</button>
  </div>

  <ConfirmActionPanel
    v-if="pendingCancel"
    action-label="取消"
    :target-name="pendingCancel.name"
    :target-id="pendingCancel.id"
    danger
    :busy="actionBusy"
    @confirm="confirmCancel"
    @dismiss="pendingCancel = null"
  />
  <RetryPanel
    v-if="pendingRetry"
    title="重试未成功项"
    :description="`${pendingRetry.name} · 已经成功的子任务保持不变，只为失败或已取消的子任务创建新 Attempt。`"
    :busy="actionBusy"
    @confirm="confirmRetry"
    @dismiss="pendingRetry = null"
  />
  <p v-if="actionNotice" class="notice success" style="margin-top: 14px">{{ actionNotice }}</p>
</template>

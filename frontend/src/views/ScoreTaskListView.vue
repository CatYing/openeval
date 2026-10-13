<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { ApiError } from "../api/client";
import { datasetsApi } from "../api/datasets";
import { scoreTasksApi } from "../api/score-tasks";
import type { ScoreTaskItem } from "../api/score-task-types";
import type { DatasetSummary } from "../api/types";
import ConfirmActionPanel from "../components/ConfirmActionPanel.vue";
import ScoreValue from "../components/ScoreValue.vue";
import { formatDateTime, formatNumber } from "../labels";

const items = ref<ScoreTaskItem[]>([]);
const nextCursor = ref<string | null>(null);
const hasMore = ref(false);
const totalItems = ref(0);
const datasets = ref<DatasetSummary[]>([]);
const query = ref("");
const datasetId = ref("");
const loading = ref(false);
const error = ref<string | null>(null);
const pendingDelete = ref<ScoreTaskItem | null>(null);
const deleteBusy = ref(false);
const actionNotice = ref<string | null>(null);

async function load(reset: boolean): Promise<void> {
  loading.value = true;
  try {
    const page = await scoreTasksApi.list({
      query: query.value,
      dataset_id: datasetId.value,
      cursor: reset ? null : nextCursor.value,
      limit: reset ? Math.max(20, Math.min(items.value.length, 100)) : 20,
    });
    items.value = reset ? page.items : [...items.value, ...page.items];
    nextCursor.value = page.next_cursor;
    hasMore.value = page.has_more;
    totalItems.value = page.total_items;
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
watch(datasetId, () => void load(true));

async function confirmDelete(): Promise<void> {
  if (!pendingDelete.value) {
    return;
  }
  deleteBusy.value = true;
  try {
    await scoreTasksApi.delete(pendingDelete.value.id);
    actionNotice.value = `已删除 ${pendingDelete.value.name}。`;
    pendingDelete.value = null;
    await load(true);
  } catch (exc) {
    actionNotice.value = exc instanceof ApiError ? `删除失败：${exc.message}（${exc.code}）` : String(exc);
  } finally {
    deleteBusy.value = false;
  }
}
</script>

<template>
  <header class="page-head">
    <div>
      <h1>成绩任务</h1>
      <p>查看通过录入方式登记的外部成绩，每个任务对应一个模型与若干评估集成绩。</p>
    </div>
    <RouterLink class="button primary" to="/score-tasks/create">录入成绩</RouterLink>
  </header>

  <section class="toolbar" aria-label="筛选成绩任务">
    <input v-model="query" type="search" aria-label="搜索成绩任务" placeholder="搜索任务名称或模型 ID" />
    <select v-model="datasetId" aria-label="评估集">
      <option value="">全部评估集</option>
      <option v-for="dataset in datasets" :key="dataset.id" :value="dataset.id">{{ dataset.pretty_name }}</option>
    </select>
  </section>

  <p v-if="error" class="notice warning">{{ error }}</p>

  <div class="table-wrap" tabindex="0" aria-label="成绩任务列表">
    <table>
      <thead>
        <tr>
          <th>任务</th>
          <th>模型 ID</th>
          <th>评估集</th>
          <th>平均得分</th>
          <th>最近更新</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="!loading && items.length === 0">
          <td colspan="6" class="muted">还没有成绩任务。</td>
        </tr>
        <tr v-for="item in items" :key="item.id">
          <td>
            <RouterLink class="table-title" :to="`/score-tasks/${item.id}`">{{ item.name }}</RouterLink>
            <span class="table-subtitle">{{ item.id }}</span>
          </td>
          <td>{{ item.model_id }}</td>
          <td>
            <div class="dataset-list">
              <span v-for="entry in item.entries" :key="entry.id" class="dataset-chip">{{ entry.pretty_name }}</span>
            </div>
          </td>
          <td>
            <ScoreValue :score="item.average_score" />
            <span class="table-subtitle">{{ formatNumber(item.entry_count) }} 条成绩</span>
          </td>
          <td>{{ formatDateTime(item.updated_at) }}</td>
          <td>
            <div class="inline-actions">
              <RouterLink class="button small" :to="`/score-tasks/${item.id}`">查看详情</RouterLink>
              <RouterLink class="button small" :to="`/score-tasks/${item.id}/edit`">编辑</RouterLink>
              <button class="button small danger" type="button" @click="pendingDelete = item">删除</button>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
  <div v-if="hasMore" class="footer-actions">
    <button class="button" type="button" :disabled="loading" @click="load(false)">
      加载更多（{{ items.length }} / {{ formatNumber(totalItems) }}）
    </button>
  </div>

  <ConfirmActionPanel
    v-if="pendingDelete"
    action-label="删除"
    subject="成绩任务"
    :target-name="pendingDelete.name"
    :target-id="pendingDelete.id"
    danger
    :busy="deleteBusy"
    @confirm="confirmDelete"
    @dismiss="pendingDelete = null"
  />
  <p v-if="actionNotice" class="notice success" style="margin-top: 14px">{{ actionNotice }}</p>
</template>

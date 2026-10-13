<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { RouterLink, useRouter } from "vue-router";
import { ApiError } from "../api/client";
import type { LeaderboardDetail, RankingItem, RankingsResponse } from "../api/leaderboard-types";
import { leaderboardsApi } from "../api/leaderboards";
import ConfirmActionPanel from "../components/ConfirmActionPanel.vue";
import RankingTable from "../components/RankingTable.vue";
import { usePolling } from "../composables/usePolling";
import { formatDateTime, formatNumber, formatRelativeTime } from "../labels";

const props = defineProps<{ leaderboardId: string }>();
const router = useRouter();

const leaderboard = ref<LeaderboardDetail | null>(null);
const rankings = ref<RankingsResponse | null>(null);
const items = ref<RankingItem[]>([]);
const modelQuery = ref("");
const error = ref<string | null>(null);
const loadingMore = ref(false);
const deleting = ref(false);
const deleteBusy = ref(false);
const actionNotice = ref<string | null>(null);

async function loadLeaderboard(): Promise<void> {
  try {
    leaderboard.value = await leaderboardsApi.get(props.leaderboardId);
    error.value = null;
  } catch (exc) {
    error.value = exc instanceof ApiError ? `${exc.message}（${exc.code}）` : String(exc);
  }
}

async function loadRankings(reset: boolean): Promise<void> {
  if (!reset && !rankings.value?.next_cursor) {
    return;
  }
  loadingMore.value = !reset;
  try {
    const page = await leaderboardsApi.rankings(props.leaderboardId, {
      query: modelQuery.value,
      cursor: reset ? null : rankings.value?.next_cursor,
      limit: reset ? Math.max(50, Math.min(items.value.length, 200)) : 50,
    });
    rankings.value = page;
    items.value = reset ? page.items : [...items.value, ...page.items];
  } catch (exc) {
    error.value = exc instanceof ApiError ? `${exc.message}（${exc.code}）` : String(exc);
  } finally {
    loadingMore.value = false;
  }
}

async function loadAll(): Promise<void> {
  await Promise.all([loadLeaderboard(), loadRankings(true)]);
}

onMounted(loadAll);
watch(() => props.leaderboardId, loadAll);

let debounce: ReturnType<typeof setTimeout> | null = null;
watch(modelQuery, () => {
  if (debounce) {
    clearTimeout(debounce);
  }
  debounce = setTimeout(() => void loadRankings(true), 300);
});

// 排名随新的评估结果变化，页面打开期间每 30 秒刷新一次
const polling = computed(() => leaderboard.value !== null && error.value === null);
usePolling(loadAll, polling, 30000);

const cards = computed(() => {
  const value = leaderboard.value;
  if (!value) {
    return [];
  }
  return [
    { label: "已排名模型", value: String(value.ranked_model_count) },
    { label: "等待完整结果", value: String(value.partial_model_count) },
    { label: "评估集", value: String(value.dataset_count) },
    { label: "最近活跃", value: formatRelativeTime(value.ranking_activity_at), small: true },
  ];
});

async function confirmDelete(): Promise<void> {
  deleteBusy.value = true;
  try {
    await leaderboardsApi.delete(props.leaderboardId);
    await router.push("/leaderboards");
  } catch (exc) {
    actionNotice.value = exc instanceof ApiError ? `删除失败：${exc.message}（${exc.code}）` : String(exc);
    deleting.value = false;
  } finally {
    deleteBusy.value = false;
  }
}
</script>

<template>
  <p v-if="error && !leaderboard" class="notice warning">{{ error }}</p>
  <template v-else-if="leaderboard">
    <header class="page-head">
      <div>
        <h1>{{ leaderboard.name }}</h1>
        <p>{{ leaderboard.description }}</p>
      </div>
      <div class="actions">
        <RouterLink class="button" :to="`/leaderboards/${leaderboard.id}/edit`">编辑榜单</RouterLink>
        <button class="button danger" type="button" @click="deleting = true">删除榜单</button>
      </div>
    </header>

    <section class="grid four">
      <article v-for="card in cards" :key="card.label" class="card metric">
        <span class="metric-label">{{ card.label }}</span>
        <strong class="metric-value" :style="card.small ? 'font-size: 18px' : ''">{{ card.value }}</strong>
      </article>
    </section>

    <ConfirmActionPanel
      v-if="deleting"
      action-label="删除"
      subject="榜单"
      :target-name="leaderboard.name"
      :target-id="leaderboard.id"
      danger
      :busy="deleteBusy"
      @confirm="confirmDelete"
      @dismiss="deleting = false"
    />
    <p v-if="actionNotice" class="notice warning" style="margin-top: 14px">{{ actionNotice }}</p>
    <p v-if="error" class="notice warning" style="margin-top: 14px">{{ error }}</p>

    <section class="section card">
      <div class="card-head">
        <div>
          <h2>评估集组成</h2>
          <p>所有评估集得分等权计算平均分，只有在全部评估集上都有成功结果或录入成绩的模型进入正式排名。</p>
        </div>
      </div>
      <div class="card-body dataset-list">
        <RouterLink v-for="dataset in leaderboard.datasets" :key="dataset.id" class="dataset-chip" :to="`/datasets/${dataset.id}`">
          {{ dataset.pretty_name }} · {{ formatNumber(dataset.sample_count) }} 样本
        </RouterLink>
      </div>
    </section>

    <section class="section">
      <div class="section-head">
        <div>
          <h2>模型排名</h2>
          <p>使用每个模型在各评估集上的最新成绩<template v-if="rankings">，计算于 {{ formatDateTime(rankings.calculated_at) }}</template>。</p>
        </div>
        <input v-model="modelQuery" type="search" aria-label="搜索模型" placeholder="搜索模型 ID" style="width: 240px" />
      </div>
      <RankingTable :columns="rankings?.dataset_columns ?? leaderboard.datasets" :items="items" />
      <div v-if="rankings" class="pagination">
        <span>已经显示 {{ items.length }} / {{ rankings.total_models }} 个模型</span>
        <div v-if="rankings.has_more" class="pagination-buttons">
          <button class="button small" type="button" :disabled="loadingMore" @click="loadRankings(false)">加载更多</button>
        </div>
      </div>
    </section>
  </template>
</template>

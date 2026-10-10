<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import type { LeaderboardItem, LeaderboardSort } from "../api/leaderboard-types";
import { leaderboardsApi } from "../api/leaderboards";
import { formatRelativeTime } from "../labels";

const items = ref<LeaderboardItem[]>([]);
const nextCursor = ref<string | null>(null);
const hasMore = ref(false);
const query = ref("");
const sort = ref<LeaderboardSort>("activity");
const loading = ref(false);
const error = ref<string | null>(null);

async function load(reset: boolean): Promise<void> {
  loading.value = true;
  try {
    const page = await leaderboardsApi.list({
      query: query.value,
      sort: sort.value,
      cursor: reset ? null : nextCursor.value,
      limit: reset ? Math.max(20, Math.min(items.value.length, 100)) : 20,
    });
    items.value = reset ? page.items : [...items.value, ...page.items];
    nextCursor.value = page.next_cursor;
    hasMore.value = page.has_more;
    error.value = null;
  } catch (exc) {
    error.value = exc instanceof Error ? exc.message : String(exc);
  } finally {
    loading.value = false;
  }
}

onMounted(() => load(true));

let debounce: ReturnType<typeof setTimeout> | null = null;
watch(query, () => {
  if (debounce) {
    clearTimeout(debounce);
  }
  debounce = setTimeout(() => void load(true), 300);
});
watch(sort, () => void load(true));
</script>

<template>
  <header class="page-head">
    <div>
      <h1>全部榜单</h1>
      <p>按照统一的 0 到 100 得分比较模型在多个评估集上的表现。</p>
    </div>
    <RouterLink class="button primary" to="/leaderboards/create">创建榜单</RouterLink>
  </header>

  <section class="toolbar" style="grid-template-columns: minmax(260px, 1fr) 180px" aria-label="筛选榜单">
    <input v-model="query" type="search" aria-label="搜索榜单" placeholder="搜索榜单名称或简介" />
    <select v-model="sort" aria-label="排序">
      <option value="activity">最近活跃</option>
      <option value="models">模型数量</option>
      <option value="datasets">评估集数量</option>
      <option value="name">名称</option>
    </select>
  </section>

  <p v-if="error" class="notice warning">{{ error }}</p>

  <section class="grid three" aria-label="榜单列表">
    <article v-for="item in items" :key="item.id" class="card catalog-card">
      <h2>
        <RouterLink :to="`/leaderboards/${item.id}`">{{ item.name }}</RouterLink>
      </h2>
      <div class="versions">{{ item.ranked_model_count }} 个模型 · {{ item.dataset_count }} 个评估集</div>
      <p class="description" :title="item.description">{{ item.description }}</p>
      <div class="dataset-list">
        <span v-for="dataset in item.dataset_preview" :key="dataset.id" class="dataset-chip">{{ dataset.pretty_name }}</span>
        <span v-if="item.remaining_dataset_count > 0" class="dataset-chip">+{{ item.remaining_dataset_count }}</span>
      </div>
      <RouterLink class="card-link" :to="`/leaderboards/${item.id}`">
        <span>{{ formatRelativeTime(item.ranking_activity_at) }}更新</span>
        <span>查看榜单 →</span>
      </RouterLink>
    </article>
    <p v-if="!loading && items.length === 0" class="muted">还没有创建任何榜单。</p>
  </section>

  <div v-if="hasMore" class="footer-actions">
    <button class="button" type="button" :disabled="loading" @click="load(false)">加载更多</button>
  </div>
</template>

<style scoped>
.catalog-card .dataset-list {
  margin-top: auto;
}
</style>

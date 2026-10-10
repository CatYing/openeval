<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { datasetsApi } from "../api/datasets";
import type { DatasetSummary } from "../api/types";
import StatusBadge from "../components/StatusBadge.vue";
import TagList from "../components/TagList.vue";
import { usePolling } from "../composables/usePolling";
import { DATASET_STATUS_LABELS, formatNumber, hubLabel } from "../labels";

const items = ref<DatasetSummary[]>([]);
const nextCursor = ref<string | null>(null);
const hasMore = ref(false);
const tags = ref<string[]>([]);
const query = ref("");
const tag = ref("");
const status = ref("");
const evaluation = ref("");
const loading = ref(false);
const error = ref<string | null>(null);

async function load(reset: boolean): Promise<void> {
  loading.value = true;
  try {
    const page = await datasetsApi.list({
      query: query.value,
      tag: tag.value,
      status: status.value,
      evaluation_enabled: evaluation.value,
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

async function loadTags(): Promise<void> {
  tags.value = (await datasetsApi.tags()).tags;
}

onMounted(async () => {
  await Promise.all([load(true), loadTags()]);
});

let debounce: ReturnType<typeof setTimeout> | null = null;
watch(query, () => {
  if (debounce) {
    clearTimeout(debounce);
  }
  debounce = setTimeout(() => void load(true), 300);
});
watch([tag, status, evaluation], () => void load(true));

const importing = computed(() => items.value.some((item) => item.status === "importing"));
usePolling(() => load(true), importing);

// 卡片只显示简介正文的第一行，跳过标题与空行
function firstLine(text: string): string {
  const line = text
    .split("\n")
    .map((part) => part.trim())
    .find((part) => part && !part.startsWith("#") && !part.startsWith("|"));
  return line ?? "";
}
</script>

<template>
  <header class="page-head">
    <div>
      <h1>全部评估集</h1>
      <p>查看已经引入的评估集、样本规模与引入状态；允许发起评估的排在前面，浅色的尚未在评估集管理中允许发起评估。</p>
    </div>
    <RouterLink class="button primary" to="/datasets/import">引入评估集</RouterLink>
  </header>

  <section class="toolbar" aria-label="筛选评估集">
    <input v-model="query" aria-label="搜索评估集" type="search" placeholder="搜索名称、benchmark 或简介" />
    <select v-model="tag" aria-label="Tag">
      <option value="">全部 Tag</option>
      <option v-for="item in tags" :key="item" :value="item">{{ item }}</option>
    </select>
    <select v-model="status" aria-label="状态">
      <option value="">全部状态</option>
      <option value="ready">引入完成</option>
      <option value="importing">引入中</option>
      <option value="failed">引入失败</option>
    </select>
    <select v-model="evaluation" aria-label="评估状态">
      <option value="">全部评估状态</option>
      <option value="true">可发起评估</option>
      <option value="false">未开放评估</option>
    </select>
  </section>

  <p v-if="error" class="notice warning">{{ error }}</p>

  <section class="grid three" aria-label="评估集列表">
    <article
      v-for="item in items"
      :key="item.id"
      class="card catalog-card"
      :class="{ dimmed: !item.evaluation_enabled }"
      :title="item.evaluation_enabled ? '' : '尚未在评估集管理中允许发起评估'"
    >
      <h2>
        <RouterLink :to="`/datasets/${item.id}`">{{ item.pretty_name }}</RouterLink>
      </h2>
      <div class="versions" :title="item.source_dataset_id">
        {{ item.benchmark_name }} · {{ hubLabel(item.dataset_hub) }} · {{ formatNumber(item.sample_count) }} 样本
      </div>
      <p class="description" :title="firstLine(item.description)">{{ firstLine(item.description) }}</p>
      <TagList :tags="item.tags" />
      <RouterLink class="card-link" :to="`/datasets/${item.id}`">
        <span class="card-badges">
          <StatusBadge :label="DATASET_STATUS_LABELS[item.status].label" :tone="DATASET_STATUS_LABELS[item.status].tone" />
          <StatusBadge v-if="item.evaluation_enabled" label="可发起评估" tone="success" />
          <StatusBadge v-else label="未开放评估" tone="neutral" />
        </span>
        <span>查看详情 →</span>
      </RouterLink>
    </article>
    <p v-if="!loading && items.length === 0" class="muted">还没有引入任何评估集。</p>
  </section>

  <div v-if="hasMore" class="footer-actions">
    <button class="button" type="button" :disabled="loading" @click="load(false)">加载更多</button>
  </div>
</template>

<style scoped>
/* 未允许发起评估的评估集用浅色表示，悬停时恢复以便阅读 */
.catalog-card.dimmed {
  opacity: 0.55;
  transition: opacity 0.15s ease;
}
.catalog-card.dimmed:hover {
  opacity: 1;
}
.card-badges {
  display: inline-flex;
  gap: 6px;
  flex-wrap: wrap;
}
</style>

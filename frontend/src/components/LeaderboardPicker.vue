<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { leaderboardsApi } from "../api/leaderboards";
import type { LeaderboardItem } from "../api/leaderboard-types";

// 按榜单批量添加评估集：勾选若干榜单，确认后取它们包含的全部评估集并集（由父组件负责与已选去重）；
// 评估集已全部添加的榜单像已选评估集一样置灰锁定
const props = defineProps<{ existingDatasetIds: string[] }>();
const emit = defineEmits<{ confirm: [datasetIds: string[]]; close: [] }>();

const leaderboards = ref<LeaderboardItem[]>([]);
const datasetIdsByLeaderboard = ref<Map<string, string[]>>(new Map());
const query = ref("");
const checked = ref<Set<string>>(new Set());
const loading = ref(false);
const error = ref<string | null>(null);

onMounted(() => void load());

async function load(): Promise<void> {
  loading.value = true;
  try {
    const items: LeaderboardItem[] = [];
    let cursor: string | null = null;
    do {
      const page = await leaderboardsApi.list({ cursor, limit: 100 });
      items.push(...page.items);
      cursor = page.has_more ? page.next_cursor : null;
    } while (cursor);
    const details = await Promise.all(items.map((item) => leaderboardsApi.get(item.id)));
    leaderboards.value = items;
    datasetIdsByLeaderboard.value = new Map(
      details.map((detail) => [detail.id, detail.datasets.map((dataset) => dataset.id)]),
    );
    error.value = null;
  } catch (exc) {
    error.value = exc instanceof Error ? exc.message : String(exc);
  } finally {
    loading.value = false;
  }
}

const existingIds = computed(() => new Set(props.existingDatasetIds));

function fullyAdded(item: LeaderboardItem): boolean {
  const ids = datasetIdsByLeaderboard.value.get(item.id);
  if (!ids || ids.length === 0) {
    return false;
  }
  return ids.every((id) => existingIds.value.has(id));
}

const filtered = computed(() => {
  const needle = query.value.trim().toLowerCase();
  if (!needle) {
    return leaderboards.value;
  }
  return leaderboards.value.filter(
    (item) => item.name.toLowerCase().includes(needle) || item.description.toLowerCase().includes(needle),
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
  const chosen = leaderboards.value.filter((item) => checked.value.has(item.id));
  if (chosen.length === 0) {
    error.value = "请选择至少一个榜单。";
    return;
  }
  const ids = new Set<string>();
  for (const item of chosen) {
    for (const id of datasetIdsByLeaderboard.value.get(item.id) ?? []) {
      ids.add(id);
    }
  }
  error.value = null;
  emit("confirm", [...ids]);
}
</script>

<template>
  <section class="section card card-body" aria-label="按榜单添加评估集">
    <div class="section-head">
      <div>
        <h2>
          按榜单添加评估集
          <span class="result-count">{{ loading ? "…" : `${filtered.length} 个榜单` }}</span>
        </h2>
        <p>勾选榜单后确认，所选榜单包含的评估集会一并加入，已添加的自动去重；置灰的榜单评估集已全部添加。</p>
      </div>
      <input v-model="query" type="search" aria-label="搜索榜单" placeholder="搜索榜单名称或简介" style="width: 240px" />
    </div>
    <div class="grid two picker-grid">
      <label
        v-for="item in filtered"
        :key="item.id"
        class="choice picker-item"
        :class="{ disabled: fullyAdded(item) }"
      >
        <input
          type="checkbox"
          :disabled="fullyAdded(item)"
          :checked="fullyAdded(item) || checked.has(item.id)"
          @change="toggle(item.id, ($event.target as HTMLInputElement).checked)"
        />
        <span class="picker-body">
          <span class="picker-title">
            <strong>{{ item.name }}</strong>
          </span>
          <span class="table-subtitle">
            {{ item.dataset_count }} 个评估集 · {{ item.ranked_model_count }} 个模型上榜
          </span>
        </span>
      </label>
      <p v-if="loading" class="muted">正在加载榜单…</p>
      <p v-else-if="filtered.length === 0" class="muted">没有匹配的榜单。</p>
    </div>
    <p v-if="error" class="notice warning" role="alert" style="margin-top: 12px">{{ error }}</p>
    <div class="footer-actions">
      <span class="muted">已勾选 {{ checked.size }} 个</span>
      <span style="flex: 1"></span>
      <button class="button" type="button" @click="emit('close')">返回</button>
      <button class="button primary" type="button" @click="confirm">确认添加</button>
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
</style>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { RouterLink, useRouter } from "vue-router";
import { ApiError } from "../api/client";
import { datasetsApi } from "../api/datasets";
import { leaderboardsApi } from "../api/leaderboards";
import type { DatasetSummary } from "../api/types";
import LeaderboardDatasetSelector from "../components/LeaderboardDatasetSelector.vue";

const props = defineProps<{ leaderboardId?: string }>();
const router = useRouter();

const editing = computed(() => Boolean(props.leaderboardId));
const name = ref("");
const description = ref("");
const selectedIds = ref<string[]>([]);
const datasets = ref<DatasetSummary[]>([]);
const loadError = ref<string | null>(null);
const formError = ref<string | null>(null);
const submitting = ref(false);

// 榜单不需要跑数据，引入失败的评估集也可以加入；引入中的状态还会变化，等引入结束后再加入
async function loadSelectableDatasets(): Promise<void> {
  const items: DatasetSummary[] = [];
  let cursor: string | null = null;
  do {
    const page = await datasetsApi.list({ cursor, limit: 100 });
    items.push(...page.items.filter((dataset) => dataset.status !== "importing"));
    cursor = page.has_more ? page.next_cursor : null;
  } while (cursor);
  datasets.value = items;
}

async function loadLeaderboard(): Promise<void> {
  if (!props.leaderboardId) {
    return;
  }
  const detail = await leaderboardsApi.get(props.leaderboardId);
  name.value = detail.name;
  description.value = detail.description;
  selectedIds.value = detail.datasets.map((dataset) => dataset.id);
}

onMounted(async () => {
  try {
    await Promise.all([loadSelectableDatasets(), loadLeaderboard()]);
  } catch (exc) {
    loadError.value = exc instanceof ApiError ? `${exc.message}（${exc.code}）` : String(exc);
  }
});

async function submit(): Promise<void> {
  if (!name.value.trim()) {
    formError.value = "请填写榜单名称";
    return;
  }
  if (!description.value.trim()) {
    formError.value = "请填写榜单简介";
    return;
  }
  if (selectedIds.value.length === 0) {
    formError.value = "榜单至少需要一个评估集。";
    return;
  }
  formError.value = null;
  submitting.value = true;
  const payload = { name: name.value.trim(), description: description.value.trim(), dataset_ids: selectedIds.value };
  try {
    const saved = props.leaderboardId
      ? await leaderboardsApi.update(props.leaderboardId, payload)
      : await leaderboardsApi.create(payload);
    await router.push(`/leaderboards/${saved.id}`);
  } catch (exc) {
    formError.value = exc instanceof ApiError ? `${exc.message}（${exc.code}）` : String(exc);
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <header class="page-head">
    <div>
      <h1>{{ editing ? "编辑榜单" : "创建榜单" }}</h1>
      <p>{{ editing ? "修改名称、简介或评估集组成，保存后排名立即按新组成计算。" : "选择一个或多个已经引入的评估集，符合条件的成功结果会自动进入排名。" }}</p>
    </div>
    <RouterLink v-if="editing" class="button" :to="`/leaderboards/${leaderboardId}`">返回榜单</RouterLink>
  </header>

  <p v-if="loadError" class="notice warning">{{ loadError }}</p>
  <form v-else @submit.prevent="submit">
    <div class="card" style="margin-bottom: 18px">
      <div class="form-section">
        <h2>基本信息</h2>
        <p>榜单名称全站唯一，忽略大小写；创建后仍可编辑。</p>
        <div class="form-grid">
          <div class="field span-two">
            <label class="required" for="leaderboard-name">榜单名称</label>
            <input id="leaderboard-name" v-model="name" required maxlength="120" placeholder="例如：代码能力综合榜" />
          </div>
          <div class="field span-two">
            <label class="required" for="leaderboard-description">简介</label>
            <textarea id="leaderboard-description" v-model="description" required rows="3" placeholder="说明榜单关注的模型能力"></textarea>
          </div>
        </div>
      </div>
    </div>

    <LeaderboardDatasetSelector v-model="selectedIds" :datasets="datasets" include-failed />

    <div class="card" style="margin-top: 18px">
      <p v-if="formError" class="notice warning" role="alert" style="margin: 18px 20px 0">{{ formError }}</p>
      <div class="footer-actions">
        <RouterLink class="button" :to="editing ? `/leaderboards/${leaderboardId}` : '/leaderboards'">取消</RouterLink>
        <button class="button primary" type="submit" :disabled="submitting">{{ editing ? "保存榜单" : "创建榜单" }}</button>
      </div>
    </div>
  </form>
</template>

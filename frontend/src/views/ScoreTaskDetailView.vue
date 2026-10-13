<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { RouterLink, useRouter } from "vue-router";
import { ApiError } from "../api/client";
import { scoreTasksApi } from "../api/score-tasks";
import type { ScoreTaskItem } from "../api/score-task-types";
import ConfirmActionPanel from "../components/ConfirmActionPanel.vue";
import ScoreValue from "../components/ScoreValue.vue";
import { formatDateTime, formatRelativeTime } from "../labels";

const props = defineProps<{ taskId: string }>();
const router = useRouter();

const task = ref<ScoreTaskItem | null>(null);
const error = ref<string | null>(null);
const deleting = ref(false);
const deleteBusy = ref(false);
const actionNotice = ref<string | null>(null);

async function load(): Promise<void> {
  try {
    task.value = await scoreTasksApi.get(props.taskId);
    error.value = null;
  } catch (exc) {
    error.value = exc instanceof ApiError ? `${exc.message}（${exc.code}）` : String(exc);
  }
}

onMounted(load);
watch(() => props.taskId, load);

const cards = computed(() => {
  const value = task.value;
  if (!value) {
    return [];
  }
  return [
    { label: "成绩条数", value: String(value.entry_count), note: "每个评估集一条" },
    { label: "平均得分", value: value.average_score === null ? "—" : value.average_score.toFixed(2), note: "各评估集得分等权平均" },
    { label: "最近更新", value: formatRelativeTime(value.updated_at), note: formatDateTime(value.updated_at) },
  ];
});

function hostname(url: string): string {
  try {
    return new URL(url).hostname;
  } catch {
    return url;
  }
}

async function confirmDelete(): Promise<void> {
  deleteBusy.value = true;
  try {
    await scoreTasksApi.delete(props.taskId);
    await router.push("/score-tasks");
  } catch (exc) {
    actionNotice.value = exc instanceof ApiError ? `删除失败：${exc.message}（${exc.code}）` : String(exc);
    deleting.value = false;
  } finally {
    deleteBusy.value = false;
  }
}
</script>

<template>
  <p v-if="error && !task" class="notice warning">{{ error }}</p>
  <template v-else-if="task">
    <header class="page-head">
      <div>
        <h1>{{ task.name }}</h1>
        <p>{{ task.id }} · {{ task.model_id }}</p>
      </div>
      <div class="actions">
        <RouterLink class="button" :to="`/score-tasks/${task.id}/edit`">编辑任务</RouterLink>
        <button class="button danger" type="button" @click="deleting = true">删除任务</button>
      </div>
    </header>

    <section class="grid three" aria-label="概况">
      <article v-for="card in cards" :key="card.label" class="card metric">
        <span class="metric-label">{{ card.label }}</span>
        <strong class="metric-value">{{ card.value }}</strong>
        <span class="metric-note">{{ card.note }}</span>
      </article>
    </section>

    <ConfirmActionPanel
      v-if="deleting"
      action-label="删除"
      subject="成绩任务"
      :target-name="task.name"
      :target-id="task.id"
      danger
      :busy="deleteBusy"
      @confirm="confirmDelete"
      @dismiss="deleting = false"
    />
    <p v-if="actionNotice" class="notice warning" style="margin-top: 14px">{{ actionNotice }}</p>
    <p v-if="error" class="notice warning" style="margin-top: 14px">{{ error }}</p>

    <section class="section">
      <div class="section-head">
        <div>
          <h2>成绩明细</h2>
          <p>每条成绩直接作为有效结果参与榜单，得分链接到信息来源。</p>
        </div>
      </div>
      <div class="table-wrap" tabindex="0" aria-label="成绩明细">
        <table>
          <thead>
            <tr>
              <th>评估集</th>
              <th>得分</th>
              <th>信息来源</th>
              <th>更新时间</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="entry in task.entries" :key="entry.id">
              <td>
                <RouterLink class="table-title" :to="`/datasets/${entry.dataset_id}`">{{ entry.pretty_name }}</RouterLink>
                <span class="table-subtitle">{{ entry.benchmark_name }}</span>
              </td>
              <td><ScoreValue :score="entry.score" /></td>
              <td>
                <a class="text-link" :href="entry.source_url" target="_blank" rel="noopener" :title="entry.source_url">
                  {{ hostname(entry.source_url) }}
                </a>
              </td>
              <td>{{ formatDateTime(entry.updated_at) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </template>
</template>

<script setup lang="ts">
import { RouterLink } from "vue-router";
import type { DatasetScore, LeaderboardDatasetRef, RankingItem } from "../api/leaderboard-types";
import { formatRelativeTime, formatScore } from "../labels";

const props = defineProps<{ columns: LeaderboardDatasetRef[]; items: RankingItem[] }>();

const RANK_CLASSES: Record<number, string> = { 1: "first", 2: "second", 3: "third" };

function rankClass(rank: number): string {
  return RANK_CLASSES[rank] ?? "";
}

// 缺少结果的模型列出还没有成功结果的评估集名称
function missingNames(item: RankingItem): string {
  return item.dataset_scores
    .filter((score) => score.score === null)
    .map((score) => props.columns.find((column) => column.id === score.dataset_id)?.pretty_name ?? score.dataset_id)
    .join("、");
}

function latestScore(item: RankingItem): DatasetScore | null {
  return item.dataset_scores.find((score) => score.completed_at !== null && score.completed_at === item.latest_result_at) ?? null;
}
</script>

<template>
  <div class="table-wrap" tabindex="0" aria-label="榜单排名">
    <table>
      <thead>
        <tr>
          <th>排名</th>
          <th>模型 ID</th>
          <th v-for="column in columns" :key="column.id">{{ column.pretty_name }}</th>
          <th>平均得分</th>
          <th>最近结果</th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="items.length === 0">
          <td :colspan="columns.length + 4" class="muted">还没有模型在这些评估集上产生成功结果。</td>
        </tr>
        <tr v-for="item in items" :key="item.model_id" :data-model-id="item.model_id">
          <td>
            <span v-if="item.rank !== null" class="rank" :class="rankClass(item.rank)">{{ item.rank }}</span>
            <span v-else class="empty-score">—</span>
          </td>
          <td>
            <strong>{{ item.model_id }}</strong>
            <span v-if="!item.complete" class="table-subtitle">缺少 {{ missingNames(item) }}</span>
          </td>
          <td v-for="score in item.dataset_scores" :key="score.dataset_id">
            <RouterLink
              v-if="score.score !== null && score.source === 'manual' && score.score_task_id"
              class="text-link"
              :to="`/score-tasks/${score.score_task_id}`"
              :aria-label="`查看 ${item.model_id} 的成绩任务`"
            >
              {{ formatScore(score.score) }}<span class="score-tag">录入</span>
            </RouterLink>
            <RouterLink
              v-else-if="score.score !== null && score.task_id"
              class="text-link"
              :to="`/evaluations/${score.task_id}`"
              :aria-label="`查看 ${item.model_id} 的得分来源`"
            >
              {{ formatScore(score.score) }}
            </RouterLink>
            <span v-else class="empty-score">缺少结果</span>
          </td>
          <td>
            <span v-if="item.average_score !== null" class="score">{{ formatScore(item.average_score) }}</span>
            <span v-else class="empty-score">—</span>
          </td>
          <td>
            <RouterLink
              v-if="latestScore(item)?.source === 'manual' && latestScore(item)?.score_task_id"
              class="text-link"
              :to="`/score-tasks/${latestScore(item)!.score_task_id}`"
            >
              {{ formatRelativeTime(item.latest_result_at) }}
            </RouterLink>
            <RouterLink
              v-else-if="latestScore(item)?.task_id"
              class="text-link"
              :to="`/evaluations/${latestScore(item)!.task_id}`"
            >
              {{ formatRelativeTime(item.latest_result_at) }}
            </RouterLink>
            <span v-else class="muted">{{ formatRelativeTime(item.latest_result_at) }}</span>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.score-tag {
  display: inline-block;
  margin-left: 6px;
  padding: 0 6px;
  border: 1px solid var(--border-strong);
  border-radius: 999px;
  font-size: 11px;
  font-weight: 500;
  color: var(--muted);
}
</style>

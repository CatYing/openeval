<script setup lang="ts">
import type { EvaluationRunItem } from "../api/evaluation-types";
import { EVALUATION_STAGE_LABELS, RUN_STATUS_LABELS, formatDuration } from "../labels";
import ProgressBar from "./ProgressBar.vue";
import ScoreValue from "./ScoreValue.vue";
import StatusBadge from "./StatusBadge.vue";

defineProps<{ runs: EvaluationRunItem[] }>();
const emit = defineEmits<{
  cancel: [run: EvaluationRunItem];
  retry: [run: EvaluationRunItem];
  resume: [run: EvaluationRunItem];
  results: [run: EvaluationRunItem];
  logs: [run: EvaluationRunItem];
}>();

function stageText(run: EvaluationRunItem): string {
  const attempt = run.current_attempt;
  if (!attempt || !attempt.stage) {
    return "";
  }
  return EVALUATION_STAGE_LABELS[attempt.stage];
}
</script>

<template>
  <div class="table-wrap" tabindex="0" aria-label="评估子任务">
    <table>
      <thead>
        <tr>
          <th>评估集</th>
          <th>状态</th>
          <th>Attempt</th>
          <th>进度</th>
          <th>得分</th>
          <th>运行时间</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="run in runs" :key="run.id" :data-run-id="run.id">
          <td>
            <strong>{{ run.dataset.pretty_name }}</strong>
            <span class="table-subtitle">{{ run.dataset.benchmark_name }}</span>
          </td>
          <td>
            <StatusBadge :label="RUN_STATUS_LABELS[run.status].label" :tone="RUN_STATUS_LABELS[run.status].tone" />
            <span v-if="stageText(run) && run.status === 'running'" class="table-subtitle">{{ stageText(run) }}</span>
            <span v-if="run.current_attempt?.error" class="table-subtitle" style="color: var(--red)">
              {{ run.current_attempt.error.code }}：{{ run.current_attempt.error.message }}
            </span>
          </td>
          <td>{{ run.attempt_count }}</td>
          <td>
            <ProgressBar :processed="run.sample_processed" :total="run.sample_total || null" />
            <span v-if="run.sample_errored > 0" class="table-subtitle">{{ run.sample_errored }} 个样本请求失败</span>
          </td>
          <td><ScoreValue :score="run.score" /></td>
          <td>{{ formatDuration(run.duration_seconds) }}</td>
          <td>
            <div class="inline-actions">
              <button v-if="run.status === 'succeeded'" class="text-link" type="button" @click="emit('results', run)">
                查看结果
              </button>
              <button class="text-link" type="button" @click="emit('logs', run)">日志</button>
              <button v-if="run.can_cancel" class="button small danger" type="button" @click="emit('cancel', run)">
                取消
              </button>
              <button v-if="run.can_retry" class="button small" type="button" @click="emit('retry', run)">重试</button>
              <button v-if="run.can_resume" class="button small" type="button" @click="emit('resume', run)">断点续评</button>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

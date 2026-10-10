<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { ApiError } from "../api/client";
import { evaluationsApi } from "../api/evaluations";
import type { EvaluationRunItem, EvaluationTaskDetail, RetryRequest, RunArtifactKind } from "../api/evaluation-types";
import ConfirmActionPanel from "../components/ConfirmActionPanel.vue";
import LogPanel from "../components/LogPanel.vue";
import ProgressBar from "../components/ProgressBar.vue";
import RetryPanel from "../components/RetryPanel.vue";
import RunTable from "../components/RunTable.vue";
import SampleResultsTable from "../components/SampleResultsTable.vue";
import ScoreValue from "../components/ScoreValue.vue";
import StatusBadge from "../components/StatusBadge.vue";
import SummaryCards from "../components/SummaryCards.vue";
import Tabs from "../components/Tabs.vue";
import { usePolling } from "../composables/usePolling";
import {
  ARTIFACT_LABELS,
  EVALUATION_STAGE_LABELS,
  JUDGE_STRATEGY_LABELS,
  RUN_STATUS_LABELS,
  TASK_STATUS_LABELS,
  formatDateTime,
  formatDuration,
  formatNumber,
  formatScore,
} from "../labels";

const props = defineProps<{ taskId: string }>();

const task = ref<EvaluationTaskDetail | null>(null);
const error = ref<string | null>(null);
const tab = ref("logs");
const logRunId = ref<string | null>(null);
const logAttemptId = ref<string | null>(null);
const resultRunId = ref<string | null>(null);
const pendingCancel = ref<{ kind: "task" | "run"; name: string; id: string } | null>(null);
const pendingRetry = ref<{ kind: "task" | "run"; mode: "retry" | "resume"; name: string; id: string } | null>(null);
const actionBusy = ref(false);
const actionNotice = ref<string | null>(null);

const TABS = [
  { key: "logs", label: "执行日志" },
  { key: "results", label: "评估结果" },
  { key: "info", label: "任务信息" },
  { key: "downloads", label: "下载文件" },
];

async function load(): Promise<void> {
  try {
    task.value = await evaluationsApi.get(props.taskId);
    error.value = null;
  } catch (exc) {
    error.value = exc instanceof ApiError ? `${exc.message}（${exc.code}）` : String(exc);
  }
}

onMounted(load);
watch(() => props.taskId, load);

const runs = computed(() => task.value?.run_details ?? []);
const active = computed(() => task.value?.status === "queued" || task.value?.status === "running");
usePolling(load, active);

watch(runs, (value) => {
  if (!value.length) {
    return;
  }
  if (!logRunId.value || !value.some((run) => run.id === logRunId.value)) {
    logRunId.value = value[0]!.id;
  }
  const logRun = value.find((run) => run.id === logRunId.value)!;
  if (!logAttemptId.value || !logRun.attempts.some((attempt) => attempt.id === logAttemptId.value)) {
    logAttemptId.value = logRun.current_attempt?.id ?? logRun.attempts[logRun.attempts.length - 1]?.id ?? null;
  }
  const succeeded = value.filter((run) => run.status === "succeeded");
  if (!resultRunId.value || !succeeded.some((run) => run.id === resultRunId.value)) {
    resultRunId.value = succeeded[0]?.id ?? null;
  }
});

const logRun = computed(() => runs.value.find((run) => run.id === logRunId.value) ?? null);
const logAttempt = computed(() => logRun.value?.attempts.find((attempt) => attempt.id === logAttemptId.value) ?? null);
const resultRun = computed(() => runs.value.find((run) => run.id === resultRunId.value) ?? null);
// 只依赖 id，任务详情每次轮询刷新时读取函数保持不变，日志面板不会被清空重读
const logLoader = computed(() => {
  const runId = logRunId.value;
  const attemptId = logAttemptId.value;
  if (!runId || !attemptId) {
    return null;
  }
  return (after: number) => evaluationsApi.attemptLogs(runId, attemptId, after);
});

const cards = computed(() => {
  const value = task.value;
  if (!value) {
    return [];
  }
  const percent = value.sample_total ? Math.round((value.sample_processed / value.sample_total) * 1000) / 10 : 0;
  return [
    { label: "总体进度", value: `${percent}%`, note: `${formatNumber(value.sample_processed)} / ${formatNumber(value.sample_total)} 个样本` },
    { label: "子任务", value: `${value.succeeded_run_count} / ${value.run_count}`, note: "成功的子任务数" },
    { label: "失败样本", value: formatNumber(value.sample_errored), note: "请求失败并被跳过的样本" },
    { label: "父任务平均分", value: formatScore(value.average_score), note: value.average_score === null ? "全部子任务成功后显示" : "各子任务得分等权平均" },
  ];
});

function selectLogRun(runId: string): void {
  logRunId.value = runId;
  const run = runs.value.find((item) => item.id === runId);
  logAttemptId.value = run?.current_attempt?.id ?? run?.attempts[run.attempts.length - 1]?.id ?? null;
}

function showResults(run: EvaluationRunItem): void {
  resultRunId.value = run.id;
  tab.value = "results";
}

function showLogs(run: EvaluationRunItem): void {
  selectLogRun(run.id);
  tab.value = "logs";
}

async function confirmCancel(): Promise<void> {
  if (!pendingCancel.value) {
    return;
  }
  actionBusy.value = true;
  try {
    if (pendingCancel.value.kind === "task") {
      await evaluationsApi.cancel(pendingCancel.value.id);
    } else {
      await evaluationsApi.cancelRun(pendingCancel.value.id);
    }
    actionNotice.value = `已取消 ${pendingCancel.value.name}。`;
    pendingCancel.value = null;
    await load();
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
    if (pendingRetry.value.kind === "task") {
      await evaluationsApi.retry(pendingRetry.value.id, payload);
    } else {
      await evaluationsApi.retryRun(pendingRetry.value.id, payload);
    }
    actionNotice.value = `已为 ${pendingRetry.value.name} 创建新的 Attempt。`;
    pendingRetry.value = null;
    await load();
  } catch (exc) {
    actionNotice.value = exc instanceof ApiError ? `操作失败：${exc.message}（${exc.code}）` : String(exc);
  } finally {
    actionBusy.value = false;
  }
}

async function download(run: EvaluationRunItem, kind: RunArtifactKind): Promise<void> {
  try {
    const response = await evaluationsApi.download(run.id, kind);
    window.open(response.url, "_blank", "noopener");
  } catch (exc) {
    actionNotice.value = exc instanceof ApiError ? `无法下载：${exc.message}` : String(exc);
  }
}

function artifactKinds(run: EvaluationRunItem): RunArtifactKind[] {
  return run.artifact_kinds.filter((kind): kind is RunArtifactKind => kind in ARTIFACT_LABELS);
}
</script>

<template>
  <p v-if="error" class="notice warning">{{ error }}</p>
  <template v-else-if="task">
    <header class="page-head">
      <div>
        <div class="inline-actions">
          <h1>{{ task.name }}</h1>
          <StatusBadge :label="TASK_STATUS_LABELS[task.status].label" :tone="TASK_STATUS_LABELS[task.status].tone" />
        </div>
        <p>{{ task.id }} · {{ task.model_id }} · 创建于 {{ formatDateTime(task.created_at) }}</p>
      </div>
      <div class="actions">
        <button v-if="task.can_cancel" class="button danger" type="button" @click="pendingCancel = { kind: 'task', name: task.name, id: task.id }">
          取消任务
        </button>
        <button v-if="task.can_retry" class="button primary" type="button" @click="pendingRetry = { kind: 'task', mode: 'retry', name: task.name, id: task.id }">
          重试未成功项
        </button>
      </div>
    </header>

    <SummaryCards :cards="cards" />

    <section class="section">
      <div class="section-head">
        <div><h2>评估子任务</h2></div>
      </div>
      <RunTable
        :runs="runs"
        @results="showResults"
        @logs="showLogs"
        @cancel="(run) => (pendingCancel = { kind: 'run', name: run.dataset.pretty_name, id: run.id })"
        @retry="(run) => (pendingRetry = { kind: 'run', mode: 'retry', name: run.dataset.pretty_name, id: run.id })"
        @resume="(run) => (pendingRetry = { kind: 'run', mode: 'resume', name: run.dataset.pretty_name, id: run.id })"
      />
    </section>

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
      :title="pendingRetry.mode === 'resume' ? '断点续评' : pendingRetry.kind === 'task' ? '重试未成功项' : '重试子任务'"
      :description="
        pendingRetry.mode === 'resume'
          ? `${pendingRetry.name} · 创建新的 Attempt，只补评上次请求失败的样本，已有结果保持不变；接口限流时可以调小并发数。`
          : `${pendingRetry.name} · 创建新的 Attempt，已经成功的结果保持不变；有上传产物时从缓存续跑。`
      "
      :confirm-label="pendingRetry.mode === 'resume' ? '确认续评' : '确认重试'"
      :busy="actionBusy"
      @confirm="confirmRetry"
      @dismiss="pendingRetry = null"
    />
    <p v-if="actionNotice" class="notice success" style="margin-top: 14px">{{ actionNotice }}</p>

    <Tabs v-model="tab" :tabs="TABS" label="任务详情" class="detail-tabs" />

    <section v-show="tab === 'logs'" class="section">
      <div class="section-head">
        <div><h2>执行日志</h2></div>
      </div>
      <div class="tabs" role="tablist" aria-label="评估集">
        <button v-for="run in runs" :key="run.id" class="tab" type="button" role="tab" :aria-selected="run.id === logRunId" @click="selectLogRun(run.id)">
          {{ run.dataset.pretty_name }}
        </button>
      </div>
      <div v-if="logRun" class="log-toolbar">
        <span v-if="logAttempt">
          <StatusBadge :label="RUN_STATUS_LABELS[logAttempt.status].label" :tone="RUN_STATUS_LABELS[logAttempt.status].tone" />
          <span class="muted" style="margin-left: 8px">
            {{ logAttempt.stage ? EVALUATION_STAGE_LABELS[logAttempt.stage] : "未开始" }}
            <template v-if="logAttempt.progress"> · {{ logAttempt.progress.processed }} / {{ logAttempt.progress.total ?? "—" }}</template>
          </span>
        </span>
        <select v-model="logAttemptId" aria-label="Attempt">
          <option v-for="attempt in logRun.attempts" :key="attempt.id" :value="attempt.id">
            Attempt {{ attempt.attempt_number }} · {{ RUN_STATUS_LABELS[attempt.status].label }}
          </option>
        </select>
      </div>
      <LogPanel
        v-if="logLoader"
        :load-logs="logLoader"
        :active="logAttempt?.status === 'queued' || logAttempt?.status === 'running'"
        :stage-label="(stage) => EVALUATION_STAGE_LABELS[stage as keyof typeof EVALUATION_STAGE_LABELS] ?? stage"
      />
    </section>

    <section v-show="tab === 'results'" class="section">
      <div class="section-head">
        <div>
          <h2>评估结果</h2>
          <p v-if="resultRun">{{ resultRun.dataset.pretty_name }} · 已经完成并公开</p>
          <p v-else>没有成功的子任务。</p>
        </div>
        <select v-model="resultRunId" aria-label="结果评估集" style="width: 220px">
          <option v-for="run in runs" :key="run.id" :value="run.id" :disabled="run.status !== 'succeeded'">
            {{ run.dataset.pretty_name }} · {{ RUN_STATUS_LABELS[run.status].label }}
          </option>
        </select>
      </div>
      <template v-if="resultRun">
        <section class="grid four" style="margin-bottom: 18px">
          <article class="card metric">
            <span class="metric-label">得分</span>
            <strong class="metric-value"><ScoreValue :score="resultRun.score" /></strong>
            <span class="metric-note">{{ resultRun.primary_metric ?? "—" }} × 100</span>
          </article>
          <article class="card metric">
            <span class="metric-label">成功样本</span>
            <strong class="metric-value">{{ formatNumber(resultRun.execution_summary?.succeeded ?? resultRun.sample_processed) }}</strong>
            <span class="metric-note">共 {{ formatNumber(resultRun.sample_total) }} 个样本</span>
          </article>
          <article class="card metric">
            <span class="metric-label">失败样本</span>
            <strong class="metric-value">{{ formatNumber(resultRun.sample_errored) }}</strong>
            <span class="metric-note">请求失败并被跳过</span>
          </article>
          <article class="card metric">
            <span class="metric-label">运行时间</span>
            <strong class="metric-value">{{ formatDuration(resultRun.duration_seconds) }}</strong>
            <span class="metric-note">Attempt {{ resultRun.attempt_count }}</span>
          </article>
        </section>
        <dl v-if="resultRun.metrics" class="key-value" style="margin-bottom: 18px">
          <div v-for="(value, key) in resultRun.metrics" :key="key"><dt>{{ key }}</dt><dd>{{ (value * 100).toFixed(2) }}</dd></div>
        </dl>
        <SampleResultsTable :run-id="resultRun.id" />
      </template>
    </section>

    <section v-show="tab === 'info'" class="section">
      <div class="section-head"><div><h2>任务信息</h2></div></div>
      <div class="card card-body">
        <dl class="key-value">
          <div><dt>任务 ID</dt><dd>{{ task.id }}</dd></div>
          <div><dt>模型 ID</dt><dd>{{ task.model_id }}</dd></div>
          <div><dt>Base URL</dt><dd>{{ task.base_url }}</dd></div>
          <div><dt>API Key</dt><dd>{{ task.api_key_configured ? "已配置" : "未配置" }}</dd></div>
          <div><dt>额外 Header</dt><dd>{{ task.extra_header_names.length ? task.extra_header_names.join(", ") : "无" }}</dd></div>
          <div><dt>评估并发数</dt><dd>{{ task.eval_batch_size }}</dd></div>
          <div v-for="(value, key) in task.generation_config" :key="key"><dt>{{ key }}</dt><dd>{{ typeof value === "object" ? JSON.stringify(value) : value }}</dd></div>
          <div><dt>EvalScope 版本</dt><dd>{{ runs.find((run) => run.evalscope_version)?.evalscope_version ?? "1.11.0" }}</dd></div>
          <div><dt>Runner 镜像</dt><dd>{{ task.runner_image }}</dd></div>
          <div><dt>Namespace</dt><dd>{{ task.kubernetes_namespace }}</dd></div>
          <div><dt>创建时间</dt><dd>{{ formatDateTime(task.created_at) }}</dd></div>
          <div><dt>完成时间</dt><dd>{{ formatDateTime(task.completed_at) }}</dd></div>
        </dl>
      </div>
      <div v-for="run in runs" :key="run.id" class="card card-body" style="margin-top: 14px">
        <h3 style="margin: 0 0 8px">{{ run.dataset.pretty_name }}</h3>
        <dl class="key-value" style="margin-bottom: 12px">
          <div><dt>裁判模型</dt><dd>{{ run.judge_profile ? run.judge_profile.name : "无（规则判分）" }}</dd></div>
          <div><dt>判分策略</dt><dd>{{ run.judge_policy ? JUDGE_STRATEGY_LABELS[run.judge_policy.strategy] : "—" }}</dd></div>
          <div><dt>沙箱服务</dt><dd>{{ run.sandbox_profile ? run.sandbox_profile.name : "无" }}</dd></div>
          <div><dt>额外参数</dt><dd>{{ Object.keys(run.extra_params).length ? JSON.stringify(run.extra_params) : "无" }}</dd></div>
        </dl>
        <h4 style="margin: 0 0 8px">覆盖值</h4>
        <pre v-if="Object.keys(run.overrides).length" class="log-view" style="min-height: 0">{{ JSON.stringify(run.overrides, null, 2) }}</pre>
        <p v-else class="muted">使用任务公共参数与 benchmark 默认值。</p>
      </div>
    </section>

    <section v-show="tab === 'downloads'" class="section">
      <div class="section-head"><div><h2>下载文件</h2><p>下载地址由接口生成，15 分钟后失效。</p></div></div>
      <div class="table-wrap" tabindex="0" aria-label="下载文件">
        <table>
          <thead><tr><th>评估集</th><th>文件</th><th>格式</th><th></th></tr></thead>
          <tbody>
            <tr v-if="runs.every((run) => run.artifact_kinds.length === 0)"><td colspan="4" class="muted">还没有可下载的文件。</td></tr>
            <template v-for="run in runs" :key="run.id">
              <tr v-for="kind in artifactKinds(run)" :key="`${run.id}-${kind}`">
                <td>{{ run.dataset.pretty_name }}</td>
                <td>{{ ARTIFACT_LABELS[kind].label }}</td>
                <td>{{ ARTIFACT_LABELS[kind].format }}</td>
                <td><button class="button small" type="button" @click="download(run, kind)">下载</button></td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>
    </section>
  </template>
</template>

<style scoped>
.detail-tabs {
  margin-top: 24px;
}
</style>

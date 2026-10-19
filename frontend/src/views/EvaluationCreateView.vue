<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";
import { ApiError } from "../api/client";
import { datasetsApi } from "../api/datasets";
import { evaluationsApi } from "../api/evaluations";
import type { ConnectionTestResponse, DatasetSelectionInput, ExtraHeader, GenerationConfigInput } from "../api/evaluation-types";
import { emptyGenerationConfig, emptyOverrides } from "../api/evaluation-types";
import { managementApi } from "../api/management";
import type { BenchmarkManagementItem, JudgeProfile, SandboxProfile } from "../api/management-types";
import type { DatasetSummary } from "../api/types";
import DatasetPicker from "../components/DatasetPicker.vue";
import GenerationConfigFields from "../components/GenerationConfigFields.vue";
import HeaderListEditor from "../components/HeaderListEditor.vue";
import LeaderboardPicker from "../components/LeaderboardPicker.vue";
import SelectedDatasetList from "../components/SelectedDatasetList.vue";
import { cleanHeaders, validateHeaders } from "../headers";
import type { SelectedDataset } from "../selected-dataset";
import { missingRequirement, usesJudge } from "../selected-dataset";

const route = useRoute();
const router = useRouter();

const name = ref("");
const modelId = ref("");
const baseUrl = ref("");
const apiKey = ref("");
const revealKey = ref(false);
const headers = ref<ExtraHeader[]>([]);
const generation = ref<GenerationConfigInput>(emptyGenerationConfig());
const generationValid = ref(true);
const overridesValid = ref(true);
const batchSize = ref(8);
const selected = ref<SelectedDataset[]>([]);
const readyDatasets = ref<DatasetSummary[]>([]);
const benchmarks = ref<Record<string, BenchmarkManagementItem>>({});
const judgeProfiles = ref<JudgeProfile[]>([]);
const sandboxProfiles = ref<SandboxProfile[]>([]);
const pickerOpen = ref<"datasets" | "leaderboards" | null>(null);
const formError = ref<string | null>(null);
const submitting = ref(false);
const testing = ref(false);
const connection = ref<ConnectionTestResponse | null>(null);

const selectedIds = computed(() => selected.value.map((item) => item.dataset.id));

function togglePicker(mode: "datasets" | "leaderboards"): void {
  pickerOpen.value = pickerOpen.value === mode ? null : mode;
}

async function loadReadyDatasets(): Promise<void> {
  const items: DatasetSummary[] = [];
  let cursor: string | null = null;
  do {
    const page = await datasetsApi.list({ status: "ready", evaluation_enabled: "true", cursor, limit: 100 });
    items.push(...page.items);
    cursor = page.has_more ? page.next_cursor : null;
  } while (cursor);
  readyDatasets.value = items;
}

async function loadManagement(): Promise<void> {
  const [page, judgeList, sandboxList] = await Promise.all([
    managementApi.listBenchmarks({ enabled: "true" }),
    managementApi.listJudgeProfiles(),
    managementApi.listSandboxProfiles(),
  ]);
  benchmarks.value = Object.fromEntries(page.items.map((item) => [item.name, item]));
  judgeProfiles.value = judgeList;
  sandboxProfiles.value = sandboxList;
}

onMounted(async () => {
  await Promise.all([loadReadyDatasets(), loadManagement()]);
  const preselected = route.query.dataset_id;
  if (typeof preselected === "string") {
    const dataset = readyDatasets.value.find((item) => item.id === preselected);
    if (dataset) {
      addDatasets([dataset]);
    }
  }
});

// 新加入的评估集先带上评估集管理里的默认裁判与沙箱配置
function addDatasets(datasets: DatasetSummary[]): void {
  const additions = datasets
    .filter((dataset) => !selectedIds.value.includes(dataset.id))
    .map((dataset): SelectedDataset => {
      const settings = benchmarks.value[dataset.benchmark_name]?.settings;
      return {
        dataset,
        overrides: emptyOverrides(),
        judge_profile_id: settings?.judge_profile?.id ?? null,
        judge_policy: settings?.judge_policy ?? null,
        sandbox_profile_id: settings?.sandbox_profile?.id ?? null,
      };
    });
  selected.value = [...selected.value, ...additions];
  pickerOpen.value = null;
}

// 按榜单批量添加：取榜单包含的评估集，与已选去重后加入
function addFromLeaderboards(datasetIds: string[]): void {
  const idSet = new Set(datasetIds);
  const additions = readyDatasets.value.filter(
    (dataset) => idSet.has(dataset.id) && !selectedIds.value.includes(dataset.id),
  );
  if (additions.length === 0) {
    formError.value = "所选榜单没有可新增的评估集（都已添加或未开放评估）。";
    pickerOpen.value = null;
    return;
  }
  addDatasets(additions);
}

function datasetPayload(item: SelectedDataset): DatasetSelectionInput {
  const benchmark = benchmarks.value[item.dataset.benchmark_name];
  const payload: DatasetSelectionInput = { dataset_id: item.dataset.id, overrides: item.overrides };
  if (usesJudge(benchmark, item.judge_policy)) {
    payload.judge_profile_id = item.judge_profile_id;
    payload.judge_policy = item.judge_policy;
  }
  if (benchmark && benchmark.requirements.sandbox_mode !== "none") {
    payload.sandbox_profile_id = item.sandbox_profile_id;
  }
  return payload;
}

function validateBaseUrl(value: string): string | null {
  let parsed: URL;
  try {
    parsed = new URL(value.trim());
  } catch {
    return "请填写有效的 http 或 https 地址";
  }
  if (!["http:", "https:"].includes(parsed.protocol) || parsed.username || parsed.password || parsed.search || parsed.hash) {
    return "Base URL 必须是 http 或 https 地址，且不包含用户信息、查询参数或 fragment";
  }
  return null;
}

function connectionPayload() {
  return {
    model_id: modelId.value.trim(),
    base_url: baseUrl.value.trim(),
    api_key: apiKey.value.trim() || null,
    extra_headers: cleanHeaders(headers.value),
  };
}

function validateConnectionFields(): string | null {
  if (!modelId.value.trim()) {
    return "请填写模型 ID";
  }
  const urlProblem = validateBaseUrl(baseUrl.value);
  if (urlProblem) {
    return urlProblem;
  }
  return validateHeaders(headers.value);
}

async function testConnection(): Promise<void> {
  const problem = validateConnectionFields();
  if (problem) {
    formError.value = problem;
    return;
  }
  formError.value = null;
  testing.value = true;
  connection.value = null;
  try {
    connection.value = await evaluationsApi.testConnection(connectionPayload());
  } catch (exc) {
    formError.value = exc instanceof ApiError ? `${exc.message}（${exc.code}）` : String(exc);
  } finally {
    testing.value = false;
  }
}

async function submit(): Promise<void> {
  const problem = validateConnectionFields();
  if (problem) {
    formError.value = problem;
    return;
  }
  if (!name.value.trim() && !modelId.value.trim()) {
    formError.value = "请填写模型 ID";
    return;
  }
  if (!generationValid.value || !overridesValid.value) {
    formError.value = "Extra body 必须是 JSON 对象";
    return;
  }
  if (selected.value.length === 0) {
    formError.value = "请至少选择一个评估集。";
    return;
  }
  for (const item of selected.value) {
    const missing = missingRequirement(item, benchmarks.value[item.dataset.benchmark_name]);
    if (missing) {
      formError.value = missing;
      return;
    }
  }
  const sandboxRuns = selected.value.filter((item) => item.sandbox_profile_id).length;
  if (sandboxRuns > 1) {
    formError.value = "一个任务里只能有一个使用沙箱服务的评估集，其余评估集请另建任务。";
    return;
  }
  formError.value = null;
  submitting.value = true;
  try {
    const task = await evaluationsApi.create({
      name: name.value.trim() || modelId.value.trim(),
      ...connectionPayload(),
      generation_config: generation.value,
      eval_batch_size: batchSize.value,
      datasets: selected.value.map(datasetPayload),
    });
    await router.push(`/evaluations/${task.id}`);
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
      <h1>发起评估</h1>
      <p>填写 OpenAI Chat Completions 兼容接口的模型信息，并选择一个或多个评估集。</p>
    </div>
  </header>

  <form class="card" @submit.prevent="submit">
    <div class="form-section">
      <h2>任务与模型</h2>
      <p>模型 ID 同时用于请求参数、任务展示和榜单身份。</p>
      <div class="form-grid">
        <div class="field">
          <label class="required" for="model-id">模型 ID</label>
          <input id="model-id" v-model="modelId" required placeholder="例如：deepseek-v4-flash" />
          <span class="field-hint">同时用于请求参数、任务展示和榜单身份。</span>
        </div>
        <div class="field">
          <label for="task-name">任务名称</label>
          <input id="task-name" v-model="name" placeholder="留空时默认与模型 ID 相同" />
          <span class="field-hint">留空时默认与模型 ID 相同。</span>
        </div>
        <div class="field span-two">
          <label class="required" for="base-url">Base URL</label>
          <input id="base-url" v-model="baseUrl" type="url" required placeholder="https://api.example.com/v1" />
          <span class="field-hint">OpenAI 兼容接口的根地址（含 /v1），平台会在其后拼接 /chat/completions；地址会公开显示。</span>
        </div>
        <div class="field span-two">
          <label for="api-key">API Key</label>
          <div class="inline-actions">
            <input id="api-key" v-model="apiKey" :type="revealKey ? 'text' : 'password'" placeholder="可以留空" style="flex: 1" />
            <button class="button small" type="button" @click="revealKey = !revealKey">{{ revealKey ? "隐藏" : "显示" }}</button>
          </div>
          <span class="field-hint">作为 Authorization: Bearer 请求头发送，只写入 Kubernetes Secret，页面不会再次返回。</span>
        </div>
      </div>
    </div>

    <div class="form-section">
      <h2>额外 Header</h2>
      <p>可以留空。Header 值只写入 Kubernetes Secret。</p>
      <HeaderListEditor v-model="headers" />
      <div class="inline-actions" style="margin-top: 14px">
        <button class="button" type="button" :disabled="testing" @click="testConnection">测试连接</button>
        <span v-if="connection && connection.ok" class="notice success">
          连接成功，耗时 {{ connection.latency_ms }} 毫秒，模型回复：{{ connection.reply_preview }}
        </span>
        <span v-if="connection && !connection.ok" class="notice warning">连接失败：{{ connection.error }}</span>
      </div>
    </div>

    <div class="form-section">
      <details class="panel">
        <summary>公共模型生成参数</summary>
        <div class="panel-content">
          <GenerationConfigFields v-model="generation" mode="task" id-prefix="task" @update:valid="(valid) => (generationValid = valid)" />
          <div class="form-grid" style="margin-top: 14px">
            <div class="field">
              <label for="batch-size">评估并发数</label>
              <input id="batch-size" v-model.number="batchSize" type="number" min="1" max="64" />
              <span class="field-hint">同时向模型接口发送的请求数。</span>
            </div>
          </div>
          <p class="notice" style="margin-top: 14px">
            固定评估全部样本、repeats=1、流式输出；每个请求最多重试 5 次，请求失败的样本会被跳过并计入失败数。
          </p>
        </div>
      </details>
    </div>

    <div class="form-section">
      <div class="section-head">
        <div>
          <h2>
            评估集
            <span class="result-count">已选 {{ selected.length }} 个</span>
          </h2>
          <p>每个评估集创建一个独立的 Kubernetes Job。</p>
        </div>
        <div class="inline-actions">
          <button class="button" type="button" @click="togglePicker('datasets')">添加评估集</button>
          <button class="button" type="button" @click="togglePicker('leaderboards')">按榜单添加</button>
        </div>
      </div>
      <SelectedDatasetList
        v-model="selected"
        :benchmarks="benchmarks"
        :judge-profiles="judgeProfiles"
        :sandbox-profiles="sandboxProfiles"
        @update:valid="(valid) => (overridesValid = valid)"
      />
      <DatasetPicker
        v-if="pickerOpen === 'datasets'"
        :datasets="readyDatasets"
        :selected-ids="selectedIds"
        @add="addDatasets"
        @close="pickerOpen = null"
      />
      <LeaderboardPicker
        v-else-if="pickerOpen === 'leaderboards'"
        :existing-dataset-ids="selectedIds"
        @confirm="addFromLeaderboards"
        @close="pickerOpen = null"
      />
    </div>

    <p v-if="formError" class="notice warning" style="margin: 0 20px">{{ formError }}</p>
    <p class="notice" style="margin: 14px 20px 18px">同一个模型 ID 与评估集存在进行中的评估时，创建请求会返回冲突任务信息。</p>
    <div class="footer-actions">
      <RouterLink class="button" to="/evaluations">取消</RouterLink>
      <button class="button primary" type="submit" :disabled="submitting">发起评估</button>
    </div>
  </form>
</template>

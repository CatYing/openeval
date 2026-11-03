<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { RouterLink, useRouter } from "vue-router";
import { ApiError } from "../api/client";
import { datasetsApi } from "../api/datasets";
import { scoreTasksApi } from "../api/score-tasks";
import type { ScoreEntryInput } from "../api/score-task-types";
import type { DatasetSummary } from "../api/types";
import DatasetPicker from "../components/DatasetPicker.vue";
import LeaderboardPicker from "../components/LeaderboardPicker.vue";
import { formatNumber } from "../labels";

const props = defineProps<{ taskId?: string }>();
const router = useRouter();

const editing = computed(() => Boolean(props.taskId));
const name = ref("");
const modelId = ref("");
const rows = ref<EntryRow[]>([]);
const selectableDatasets = ref<DatasetSummary[]>([]);
// 任务里已经用过、但当前不在可选列表里的评估集，编辑时仍要保留为可选项
const extraOptions = ref<DatasetOption[]>([]);
const pickerOpen = ref<"datasets" | "leaderboards" | null>(null);
const loadError = ref<string | null>(null);
const formError = ref<string | null>(null);
const submitting = ref(false);

function togglePicker(mode: "datasets" | "leaderboards"): void {
  pickerOpen.value = pickerOpen.value === mode ? null : mode;
}

let rowKey = 0;

interface EntryRow {
  key: number;
  dataset_id: string;
  score: number | null;
  source_url: string;
}

interface DatasetOption {
  id: string;
  pretty_name: string;
  sample_count: number | null;
}

// 成绩录入不跑数据，引入失败的评估集也可以选；引入中的状态还会变化，等引入结束后再选
async function loadSelectableDatasets(): Promise<void> {
  const items: DatasetSummary[] = [];
  let cursor: string | null = null;
  do {
    const page = await datasetsApi.list({ cursor, limit: 100 });
    items.push(...page.items.filter((dataset) => dataset.status !== "importing"));
    cursor = page.has_more ? page.next_cursor : null;
  } while (cursor);
  selectableDatasets.value = items;
}

async function loadTask(): Promise<void> {
  if (!props.taskId) {
    return;
  }
  const task = await scoreTasksApi.get(props.taskId);
  name.value = task.name;
  modelId.value = task.model_id;
  rows.value = task.entries.map((entry) => ({
    key: rowKey++,
    dataset_id: entry.dataset_id,
    score: entry.score,
    source_url: entry.source_url,
  }));
  const selectableIds = new Set(selectableDatasets.value.map((dataset) => dataset.id));
  extraOptions.value = task.entries
    .filter((entry) => !selectableIds.has(entry.dataset_id))
    .map((entry) => ({ id: entry.dataset_id, pretty_name: entry.pretty_name, sample_count: null }));
}

onMounted(async () => {
  try {
    await Promise.all([loadSelectableDatasets(), loadTask()]);
  } catch (exc) {
    loadError.value = exc instanceof ApiError ? `${exc.message}（${exc.code}）` : String(exc);
  }
});

const datasetOptions = computed<DatasetOption[]>(() => {
  const selectableOptions = selectableDatasets.value.map((dataset) => ({
    id: dataset.id,
    pretty_name: dataset.pretty_name,
    sample_count: dataset.sample_count,
  }));
  const seen = new Set(selectableOptions.map((option) => option.id));
  return [...selectableOptions, ...extraOptions.value.filter((option) => !seen.has(option.id))];
});

const usedDatasetIds = computed(() => new Set(rows.value.map((row) => row.dataset_id).filter(Boolean)));

const usedIds = computed(() => Array.from(usedDatasetIds.value));

function datasetLabel(dataset: DatasetOption): string {
  const count = dataset.sample_count === null ? "" : ` · ${formatNumber(dataset.sample_count)} 样本`;
  return `${dataset.pretty_name}${count}`;
}

function addDatasets(datasets: DatasetSummary[]): void {
  rows.value = [
    ...rows.value,
    ...datasets.map((dataset) => ({ key: rowKey++, dataset_id: dataset.id, score: null, source_url: "" })),
  ];
  pickerOpen.value = null;
}

// 按榜单批量添加：取榜单包含的评估集，与已录入的去重后加入
function addFromLeaderboards(datasetIds: string[]): void {
  const idSet = new Set(datasetIds);
  const additions = selectableDatasets.value.filter((dataset) => idSet.has(dataset.id) && !usedDatasetIds.value.has(dataset.id));
  if (additions.length === 0) {
    formError.value = "所选榜单没有可新增的评估集（都已添加或正在引入）。";
    pickerOpen.value = null;
    return;
  }
  addDatasets(additions);
}

function removeRow(row: EntryRow): void {
  rows.value = rows.value.filter((item) => item.key !== row.key);
}

function validateSourceUrl(value: string): string | null {
  try {
    const parsed = new URL(value.trim());
    if (!["http:", "https:"].includes(parsed.protocol) || !parsed.hostname) {
      return "信息来源必须是 http 或 https 地址";
    }
    return null;
  } catch {
    return "信息来源必须是有效的 http 或 https 地址";
  }
}

function validate(): string | null {
  if (!editing.value && !modelId.value.trim()) {
    return "请填写模型 ID";
  }
  if (rows.value.length === 0) {
    return "请至少填写一条成绩";
  }
  for (const row of rows.value) {
    if (!row.dataset_id) {
      return "每条成绩都要选择评估集";
    }
    if (row.score === null || Number.isNaN(row.score) || row.score < 0 || row.score > 100) {
      return "得分必须在 0 到 100 之间";
    }
    const urlProblem = validateSourceUrl(row.source_url);
    if (urlProblem) {
      return urlProblem;
    }
  }
  return null;
}

async function submit(): Promise<void> {
  const problem = validate();
  if (problem) {
    formError.value = problem;
    return;
  }
  formError.value = null;
  submitting.value = true;
  const taskName = name.value.trim() || modelId.value.trim();
  const entries: ScoreEntryInput[] = rows.value.map((row) => ({
    dataset_id: row.dataset_id,
    score: row.score!,
    source_url: row.source_url.trim(),
  }));
  try {
    const saved = editing.value
      ? await scoreTasksApi.update(props.taskId!, { name: taskName, entries })
      : await scoreTasksApi.create({ name: taskName, model_id: modelId.value.trim(), entries });
    await router.push(`/score-tasks/${saved.id}`);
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
      <h1>{{ editing ? "编辑成绩任务" : "录入成绩" }}</h1>
      <p>
        {{
          editing
            ? "修改任务名称或各评估集的得分与信息来源，改动过的成绩按修改时间参与榜单比较。"
            : "填写模型 ID 与各评估集的得分和信息来源，录入后立即作为有效成绩参与榜单。"
        }}
      </p>
    </div>
    <RouterLink v-if="editing" class="button" :to="`/score-tasks/${taskId}`">返回任务</RouterLink>
  </header>

  <p v-if="loadError" class="notice warning">{{ loadError }}</p>
  <form v-else @submit.prevent="submit">
    <div class="card" style="margin-bottom: 18px">
      <div class="form-section">
        <h2>基本信息</h2>
        <p>模型 ID 同时用于任务展示和榜单身份。</p>
        <div class="form-grid">
          <div class="field">
            <label class="required" for="score-task-model">模型 ID</label>
            <input
              id="score-task-model"
              v-model="modelId"
              required
              maxlength="200"
              placeholder="例如：qwen-max"
              :disabled="editing"
            />
            <span v-if="editing" class="field-hint">模型 ID 创建后不能修改。</span>
            <span v-else class="field-hint">同时用于任务展示和榜单身份。</span>
          </div>
          <div class="field">
            <label for="score-task-name">任务名称</label>
            <input id="score-task-name" v-model="name" maxlength="200" placeholder="留空时默认与模型 ID 相同" />
            <span class="field-hint">留空时默认与模型 ID 相同。</span>
          </div>
        </div>
      </div>
    </div>

    <div class="card" style="margin-bottom: 18px">
      <div class="form-section">
        <h2>
          成绩明细
          <span class="result-count">已选 {{ rows.length }} 个</span>
        </h2>
        <p>每个评估集填写一条成绩，得分为 0 到 100，信息来源用于追溯分数出处。</p>
        <div v-for="row in rows" :key="row.key" class="entry-row">
          <div class="form-grid">
            <div class="field">
              <label>评估集</label>
              <select v-model="row.dataset_id" aria-label="评估集">
                <option value="" disabled>请选择评估集</option>
                <option
                  v-for="dataset in datasetOptions"
                  :key="dataset.id"
                  :value="dataset.id"
                  :disabled="usedDatasetIds.has(dataset.id) && row.dataset_id !== dataset.id"
                >
                  {{ datasetLabel(dataset) }}
                </option>
              </select>
            </div>
            <div class="field">
              <label>得分</label>
              <input v-model.number="row.score" type="number" min="0" max="100" step="0.01" placeholder="0 - 100" />
            </div>
            <div class="field span-two">
              <label>信息来源</label>
              <input v-model="row.source_url" type="url" placeholder="https://example.com/report" />
            </div>
          </div>
          <button class="button small danger" type="button" @click="removeRow(row)">移除</button>
        </div>
        <div v-if="rows.length === 0" class="muted" style="margin-bottom: 14px">还没有添加评估集成绩。</div>
        <div class="inline-actions" style="margin-bottom: 14px">
          <button class="button" type="button" @click="togglePicker('datasets')">添加评估集</button>
          <button class="button" type="button" @click="togglePicker('leaderboards')">按榜单添加</button>
        </div>
        <DatasetPicker
          v-if="pickerOpen === 'datasets'"
          :datasets="selectableDatasets"
          :selected-ids="usedIds"
          include-failed
          @add="addDatasets"
          @close="pickerOpen = null"
        />
        <LeaderboardPicker
          v-else-if="pickerOpen === 'leaderboards'"
          :existing-dataset-ids="usedIds"
          @confirm="addFromLeaderboards"
          @close="pickerOpen = null"
        />
      </div>
    </div>

    <div class="card">
      <p v-if="formError" class="notice warning" role="alert" style="margin: 18px 20px 0">{{ formError }}</p>
      <div class="footer-actions">
        <RouterLink class="button" :to="editing ? `/score-tasks/${taskId}` : '/score-tasks'">取消</RouterLink>
        <button class="button primary" type="submit" :disabled="submitting">
          {{ editing ? "保存成绩任务" : "录入成绩" }}
        </button>
      </div>
    </div>
  </form>
</template>

<style scoped>
.entry-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 8px;
  align-items: end;
  padding: 14px;
  margin-bottom: 10px;
  border: 1px solid var(--border);
  border-radius: 10px;
}
</style>

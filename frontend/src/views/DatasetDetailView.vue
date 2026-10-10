<script setup lang="ts">
import { marked } from "marked";
import { computed, onMounted, ref, watch } from "vue";
import { RouterLink, useRouter } from "vue-router";
import { ApiError } from "../api/client";
import { datasetsApi, importsApi } from "../api/datasets";
import type { DatasetDetail } from "../api/types";
import ConfirmActionPanel from "../components/ConfirmActionPanel.vue";
import ImportLogPanel from "../components/ImportLogPanel.vue";
import StatusBadge from "../components/StatusBadge.vue";
import TagList from "../components/TagList.vue";
import { usePolling } from "../composables/usePolling";
import {
  DATASET_STATUS_LABELS,
  IMPORT_STAGE_LABELS,
  IMPORT_STATUS_LABELS,
  cellText,
  formatBytes,
  formatDateTime,
  formatNumber,
  hubLabel,
  metricNames,
  normalizeTagsText,
} from "../labels";

const props = defineProps<{ datasetId: string }>();
const router = useRouter();

const dataset = ref<DatasetDetail | null>(null);
const error = ref<string | null>(null);
const editDescription = ref("");
const editTags = ref("");
const saving = ref(false);
const saveNotice = ref<string | null>(null);
const actionNotice = ref<string | null>(null);
const reimporting = ref(false);
const deleting = ref(false);
const deleteBusy = ref(false);

async function confirmDelete(): Promise<void> {
  if (!dataset.value) {
    return;
  }
  deleteBusy.value = true;
  try {
    await datasetsApi.delete(dataset.value.id);
    await router.push("/datasets");
  } catch (exc) {
    actionNotice.value = exc instanceof ApiError ? `无法删除：${exc.message}（${exc.code}）` : String(exc);
    deleting.value = false;
  } finally {
    deleteBusy.value = false;
  }
}

async function load(): Promise<void> {
  try {
    dataset.value = await datasetsApi.get(props.datasetId);
    error.value = null;
  } catch (exc) {
    error.value = exc instanceof ApiError ? `${exc.message}（${exc.code}）` : String(exc);
  }
}

onMounted(load);
watch(() => props.datasetId, load);
watch(dataset, (value) => {
  if (value && !saving.value) {
    editDescription.value = value.description;
    editTags.value = value.tags.join(", ");
  }
});

const importing = computed(() => dataset.value?.status === "importing");
usePolling(load, importing);

const descriptionHtml = computed(() => (dataset.value ? marked.parse(dataset.value.description, { async: false }) : ""));
const previewColumns = computed(() => {
  if (!dataset.value) {
    return [];
  }
  if (dataset.value.columns.length) {
    return dataset.value.columns.map((column) => column.name);
  }
  return Object.keys(dataset.value.sample_preview[0] ?? {});
});

async function save(): Promise<void> {
  if (!dataset.value) {
    return;
  }
  saving.value = true;
  try {
    dataset.value = await datasetsApi.update(dataset.value.id, {
      description: editDescription.value,
      tags: normalizeTagsText(editTags.value),
    });
    saveNotice.value = "基本信息已经保存。";
  } catch (exc) {
    saveNotice.value = exc instanceof ApiError ? `保存失败：${exc.message}` : `保存失败：${String(exc)}`;
  } finally {
    saving.value = false;
  }
}

async function reimport(): Promise<void> {
  if (!dataset.value) {
    return;
  }
  reimporting.value = true;
  try {
    await importsApi.create({ benchmark_name: dataset.value.benchmark_name });
    await router.push({ path: "/datasets/import", query: { tab: "tasks" } });
  } catch (exc) {
    actionNotice.value = exc instanceof ApiError ? `无法重新引入：${exc.message}（${exc.code}）` : String(exc);
  } finally {
    reimporting.value = false;
  }
}

async function downloadManifest(): Promise<void> {
  if (!dataset.value) {
    return;
  }
  try {
    const download = await datasetsApi.download(dataset.value.id);
    window.open(download.url, "_blank", "noopener");
  } catch (exc) {
    actionNotice.value = exc instanceof ApiError ? `无法下载：${exc.message}` : String(exc);
  }
}

function isLong(value: unknown): boolean {
  return cellText(value).length > 120 || cellText(value).includes("\n");
}
</script>

<template>
  <p v-if="error" class="notice warning">{{ error }}</p>
  <template v-else-if="dataset">
    <header class="page-head">
      <div>
        <div class="inline-actions">
          <h1>{{ dataset.pretty_name }}</h1>
          <StatusBadge :label="DATASET_STATUS_LABELS[dataset.status].label" :tone="DATASET_STATUS_LABELS[dataset.status].tone" />
        </div>
        <p>{{ dataset.benchmark_name }} · {{ hubLabel(dataset.dataset_hub) }} · {{ dataset.source_dataset_id }}</p>
        <TagList :tags="dataset.tags" style="margin-top: 12px" />
      </div>
      <div class="actions">
        <button class="button" type="button" :disabled="!dataset.download_available" @click="downloadManifest">
          下载 Manifest
        </button>
        <button class="button" type="button" :disabled="dataset.status === 'importing' || reimporting" @click="reimport">
          重新引入
        </button>
        <button class="button danger" type="button" :disabled="dataset.status === 'importing'" @click="deleting = true">
          删除评估集
        </button>
        <RouterLink
          v-if="dataset.status === 'ready' && dataset.evaluation_enabled"
          class="button primary"
          :to="{ path: '/evaluations/create', query: { dataset_id: dataset.id } }"
        >
          发起评估
        </RouterLink>
        <button
          v-else-if="dataset.status === 'ready'"
          class="button primary"
          type="button"
          disabled
          title="需要先在评估集管理中允许该评估集发起评估"
        >
          发起评估
        </button>
      </div>
    </header>
    <p v-if="actionNotice" class="notice warning">{{ actionNotice }}</p>
    <ConfirmActionPanel
      v-if="deleting"
      action-label="删除"
      subject="评估集"
      :target-name="dataset.pretty_name"
      :target-id="dataset.id"
      danger
      :busy="deleteBusy"
      @confirm="confirmDelete"
      @dismiss="deleting = false"
    />

    <details class="panel">
      <summary>编辑基本信息</summary>
      <form class="panel-content form-grid" @submit.prevent="save">
        <div class="field span-two">
          <label for="edit-description">简介</label>
          <textarea id="edit-description" v-model="editDescription" rows="8"></textarea>
        </div>
        <div class="field span-two">
          <label for="edit-tags">Tag</label>
          <input id="edit-tags" v-model="editTags" />
          <span class="field-hint">名称保持不变，Tag 忽略大小写去重。</span>
        </div>
        <div class="span-two inline-actions">
          <button class="button primary" type="submit" :disabled="saving">保存</button>
          <span v-if="saveNotice" class="notice success">{{ saveNotice }}</span>
        </div>
      </form>
    </details>

    <section class="section">
      <div class="section-head">
        <div><h2>基本信息</h2><p>来自 EvalScope 登记信息与引入结果。</p></div>
      </div>
      <div class="card card-body">
        <dl class="key-value">
          <div><dt>Eval split</dt><dd>{{ dataset.eval_split ?? "—" }}</dd></div>
          <div><dt>Train split</dt><dd>{{ dataset.train_split ?? "—" }}</dd></div>
          <div><dt>Subset</dt><dd>{{ dataset.subset_list.join(", ") }}</dd></div>
          <div><dt>指标</dt><dd>{{ metricNames(dataset.metric_list).join(", ") }}</dd></div>
          <div><dt>主要指标</dt><dd>{{ dataset.primary_metric ?? "—" }}</dd></div>
          <div><dt>Few-shot</dt><dd>{{ dataset.few_shot_num }}</dd></div>
          <div><dt>类别</dt><dd>{{ dataset.category ?? "—" }}</dd></div>
          <div><dt>样本数</dt><dd>{{ formatNumber(dataset.sample_count) }}</dd></div>
          <div><dt>快照大小</dt><dd>{{ formatBytes(dataset.total_size_bytes) }}</dd></div>
          <div><dt>引入时间</dt><dd>{{ formatDateTime(dataset.imported_at) }}</dd></div>
          <div><dt>EvalScope 版本</dt><dd>{{ dataset.evalscope_version ?? "—" }}</dd></div>
          <div><dt>内容哈希</dt><dd class="truncate" :title="dataset.content_sha256 ?? ''">{{ dataset.content_sha256 ?? "—" }}</dd></div>
          <div><dt>存储前缀</dt><dd class="truncate" :title="dataset.storage_prefix ?? ''">{{ dataset.storage_prefix ?? "—" }}</dd></div>
          <div v-for="split in dataset.split_counts" :key="split.split"><dt>Split {{ split.split }}</dt><dd>{{ formatNumber(split.sample_count) }} 样本</dd></div>
        </dl>
      </div>
    </section>

    <section class="section">
      <div class="section-head"><div><h2>简介</h2></div></div>
      <div class="card card-body markdown" v-html="descriptionHtml"></div>
    </section>

    <section v-if="dataset.latest_import" class="section">
      <div class="section-head">
        <div>
          <h2>最近引入任务</h2>
          <p>
            {{ dataset.latest_import.id }}
            <span v-if="dataset.latest_import.stage"> · {{ IMPORT_STAGE_LABELS[dataset.latest_import.stage] }}</span>
          </p>
        </div>
        <StatusBadge
          :label="IMPORT_STATUS_LABELS[dataset.latest_import.status].label"
          :tone="IMPORT_STATUS_LABELS[dataset.latest_import.status].tone"
        />
      </div>
      <p v-if="dataset.latest_import.error" class="notice warning">
        {{ dataset.latest_import.error.code }}：{{ dataset.latest_import.error.message }}
      </p>
      <ImportLogPanel :import-id="dataset.latest_import.id" :active="importing" />
    </section>

    <section class="section">
      <div class="section-head"><div><h2>字段</h2><p>来自快照中 eval split 的原始记录结构。</p></div></div>
      <div class="table-wrap" tabindex="0" aria-label="字段列表">
        <table>
          <thead><tr><th>字段</th><th>类型</th></tr></thead>
          <tbody>
            <tr v-if="dataset.columns.length === 0"><td colspan="2" class="muted">引入完成后显示</td></tr>
            <tr v-for="column in dataset.columns" :key="column.name"><td>{{ column.name }}</td><td>{{ column.data_type }}</td></tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="section">
      <div class="section-head">
        <div><h2>样本预览</h2><p>快照中 eval split 的前 {{ dataset.sample_preview.length }} 条记录，过长的内容已截断。</p></div>
      </div>
      <div class="table-wrap" tabindex="0" aria-label="样本预览">
        <table>
          <thead><tr><th v-for="column in previewColumns" :key="column">{{ column }}</th></tr></thead>
          <tbody>
            <tr v-if="dataset.sample_preview.length === 0"><td :colspan="Math.max(1, previewColumns.length)" class="muted">引入完成后显示</td></tr>
            <tr v-for="(row, index) in dataset.sample_preview" :key="index">
              <td v-for="column in previewColumns" :key="column" :class="{ truncate: !isLong(row[column]) }">
                <details v-if="isLong(row[column])">
                  <summary class="text-link">展开内容</summary>
                  <pre>{{ cellText(row[column]) }}</pre>
                </details>
                <template v-else>{{ cellText(row[column]) }}</template>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </template>
</template>

<style scoped>
.markdown :deep(h2) {
  margin: 14px 0 8px;
  font-size: 15px;
}
.markdown :deep(h2:first-child) {
  margin-top: 0;
}
.markdown :deep(ul) {
  padding-left: 20px;
}
.markdown :deep(code) {
  font-family: "SFMono-Regular", Consolas, monospace;
  font-size: 12px;
}
pre {
  max-width: 520px;
  white-space: pre-wrap;
  word-break: break-word;
}
</style>

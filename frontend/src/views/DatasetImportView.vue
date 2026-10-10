<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";
import { ApiError } from "../api/client";
import { catalogApi, importsApi } from "../api/datasets";
import type { BenchmarkCatalogDetail, BenchmarkCatalogItem, DatasetImportItem } from "../api/types";
import BenchmarkCatalogPicker from "../components/BenchmarkCatalogPicker.vue";
import ConfirmActionPanel from "../components/ConfirmActionPanel.vue";
import ImportTaskTable from "../components/ImportTaskTable.vue";
import Tabs from "../components/Tabs.vue";
import { usePolling } from "../composables/usePolling";
import {
  DATASET_STATUS_LABELS,
  SANDBOX_MODE_LABELS,
  SCORING_LABELS,
  formatNumber,
  hubLabel,
  metricNames,
  normalizeTagsText,
} from "../labels";

const route = useRoute();
const router = useRouter();

const PAGE_TABS = [
  { key: "import", label: "引入" },
  { key: "tasks", label: "引入任务列表" },
];
const SOURCE_TABS = [
  { key: "evalscope", label: "从 EvalScope 引入" },
  { key: "upload", label: "用户上传", disabled: true, hint: "暂未开放" },
];

const pageTab = ref(route.query.tab === "tasks" ? "tasks" : "import");
const sourceTab = ref("evalscope");
watch(pageTab, (value) => {
  void router.replace({ query: value === "tasks" ? { tab: "tasks" } : {} });
  if (value === "tasks") {
    void loadTasks(true);
  }
});

// 引入表单
const catalog = ref<BenchmarkCatalogItem[]>([]);
const selectedName = ref<string | null>(null);
const selected = ref<BenchmarkCatalogDetail | null>(null);
const description = ref("");
const tagsText = ref("");
const submitting = ref(false);
const formError = ref<string | null>(null);
const formNotice = ref<string | null>(null);

async function loadCatalog(): Promise<void> {
  catalog.value = (await catalogApi.list()).items;
}

async function select(benchmarkName: string): Promise<void> {
  selectedName.value = benchmarkName;
  formError.value = null;
  formNotice.value = null;
  const detail = await catalogApi.get(benchmarkName);
  selected.value = detail;
  description.value = detail.description;
  tagsText.value = detail.tags.join(", ");
}

async function submit(): Promise<void> {
  if (!selected.value) {
    formError.value = "请先选择一个 benchmark";
    return;
  }
  submitting.value = true;
  formError.value = null;
  try {
    await importsApi.create({
      benchmark_name: selected.value.benchmark_name,
      description: description.value,
      tags: normalizeTagsText(tagsText.value),
    });
    formNotice.value = `已创建 ${selected.value.pretty_name} 的引入任务，可在“引入任务列表”查看状态。`;
    await loadCatalog();
    pageTab.value = "tasks";
  } catch (exc) {
    formError.value = exc instanceof ApiError ? `${exc.message}（${exc.code}）` : String(exc);
  } finally {
    submitting.value = false;
  }
}

// 引入任务列表
const tasks = ref<DatasetImportItem[]>([]);
const tasksCursor = ref<string | null>(null);
const tasksHasMore = ref(false);
const tasksQuery = ref("");
const tasksStatus = ref("");
const tasksLoading = ref(false);
const tasksError = ref<string | null>(null);
const pendingAction = ref<{ type: "cancel" | "retry"; item: DatasetImportItem } | null>(null);
const actionBusy = ref(false);
const actionNotice = ref<string | null>(null);

async function loadTasks(reset: boolean): Promise<void> {
  tasksLoading.value = true;
  try {
    const page = await importsApi.list({
      query: tasksQuery.value,
      status: tasksStatus.value,
      cursor: reset ? null : tasksCursor.value,
      limit: reset ? Math.max(20, Math.min(tasks.value.length, 100)) : 20,
    });
    tasks.value = reset ? page.items : [...tasks.value, ...page.items];
    tasksCursor.value = page.next_cursor;
    tasksHasMore.value = page.has_more;
    tasksError.value = null;
  } catch (exc) {
    tasksError.value = exc instanceof Error ? exc.message : String(exc);
  } finally {
    tasksLoading.value = false;
  }
}

let debounce: ReturnType<typeof setTimeout> | null = null;
watch(tasksQuery, () => {
  if (debounce) {
    clearTimeout(debounce);
  }
  debounce = setTimeout(() => void loadTasks(true), 300);
});
watch(tasksStatus, () => void loadTasks(true));

const hasActiveTasks = computed(
  () => pageTab.value === "tasks" && tasks.value.some((item) => item.status === "queued" || item.status === "running"),
);
usePolling(() => loadTasks(true), hasActiveTasks);

async function confirmAction(): Promise<void> {
  if (!pendingAction.value) {
    return;
  }
  const { type, item } = pendingAction.value;
  actionBusy.value = true;
  try {
    if (type === "cancel") {
      await importsApi.cancel(item.id);
      actionNotice.value = `已取消 ${item.dataset.pretty_name} 的引入任务。`;
    } else {
      const created = await importsApi.retry(item.id);
      actionNotice.value = `已为 ${item.dataset.pretty_name} 创建新的引入任务 ${created.id}。`;
    }
    pendingAction.value = null;
    await Promise.all([loadTasks(true), loadCatalog()]);
  } catch (exc) {
    actionNotice.value = exc instanceof ApiError ? `操作失败：${exc.message}（${exc.code}）` : `操作失败：${String(exc)}`;
  } finally {
    actionBusy.value = false;
  }
}

onMounted(async () => {
  await loadCatalog();
  if (pageTab.value === "tasks") {
    await loadTasks(true);
  }
});
</script>

<template>
  <header class="page-head">
    <div>
      <h1>引入评估集</h1>
      <p>从 EvalScope 支持的 benchmark 中选择评估集，下载快照并保存到平台存储。</p>
    </div>
  </header>

  <Tabs v-model="pageTab" :tabs="PAGE_TABS" label="引入页面" />

  <section v-show="pageTab === 'import'" role="tabpanel" aria-label="引入">
    <div class="card">
      <div class="source-tabs">
        <Tabs v-model="sourceTab" :tabs="SOURCE_TABS" label="数据来源" />
      </div>
      <div class="import-layout">
        <div class="form-section">
          <h2>选择 benchmark</h2>
          <p>列表来自 EvalScope 登记的全部 LLM benchmark，灰色项不支持快照方式引入；能否发起评估在评估集管理中设置。</p>
          <BenchmarkCatalogPicker :items="catalog" :selected="selectedName" @select="select" />
        </div>
        <form class="form-section" @submit.prevent="submit">
          <h2>引入信息</h2>
          <p v-if="!selected">选择左侧的 benchmark 后，这里会显示它的登记信息。</p>
          <template v-else>
            <dl class="key-value">
              <div><dt>名称</dt><dd>{{ selected.pretty_name }}</dd></div>
              <div><dt>benchmark</dt><dd>{{ selected.benchmark_name }}</dd></div>
              <div><dt>来源</dt><dd>{{ hubLabel('modelscope') }} · {{ selected.dataset_id }}</dd></div>
              <div><dt>Eval split</dt><dd>{{ selected.eval_split ?? '—' }}</dd></div>
              <div>
                <dt>Subset</dt>
                <dd>
                  {{ selected.import_subsets.join(', ') }}
                  <span v-if="selected.import_subsets.length < selected.subset_list.length" class="muted">
                    （共 {{ selected.subset_list.length }} 个可选，在评估集管理中调整）
                  </span>
                </dd>
              </div>
              <div><dt>指标</dt><dd>{{ metricNames(selected.metric_list).join(', ') }}</dd></div>
              <div><dt>样本数</dt><dd>{{ formatNumber(selected.sample_count) }}</dd></div>
              <div><dt>Few-shot</dt><dd>{{ selected.few_shot_num }}</dd></div>
              <div><dt>判分</dt><dd>{{ SCORING_LABELS[selected.scoring_policy].label }}</dd></div>
              <div><dt>沙箱</dt><dd>{{ SANDBOX_MODE_LABELS[selected.sandbox_mode].label }}</dd></div>
              <div><dt>额外依赖</dt><dd>{{ selected.pip_requirements.length ? selected.pip_requirements.join(", ") : "无" }}</dd></div>
            </dl>
            <p v-if="selected.dataset" class="notice warning" style="margin-top: 14px">
              该 benchmark 已经引入（{{ DATASET_STATUS_LABELS[selected.dataset.status].label }}），再次引入会用新的快照替换现有数据。
            </p>
            <div class="form-grid" style="margin-top: 18px">
              <div class="field span-two">
                <label for="import-description">简介</label>
                <textarea id="import-description" v-model="description" rows="8"></textarea>
                <span class="field-hint">默认取 EvalScope 登记的英文说明，支持 Markdown。</span>
              </div>
              <div class="field span-two">
                <label for="import-tags">Tag</label>
                <input id="import-tags" v-model="tagsText" placeholder="用逗号分隔，例如：Math, Reasoning" />
                <span class="field-hint">最多 20 个，每个最多 32 个字符，忽略大小写去重。</span>
              </div>
            </div>
          </template>
          <p v-if="formError" class="notice warning" style="margin-top: 14px">{{ formError }}</p>
          <div class="footer-actions">
            <RouterLink class="button" to="/datasets">取消</RouterLink>
            <button class="button primary" type="submit" :disabled="!selected || submitting">开始引入</button>
          </div>
        </form>
      </div>
    </div>
  </section>

  <section v-show="pageTab === 'tasks'" role="tabpanel" aria-label="引入任务列表">
    <p v-if="formNotice" class="notice success" style="margin-bottom: 14px">{{ formNotice }}</p>
    <div class="toolbar" style="grid-template-columns: minmax(220px, 1fr) 180px">
      <input v-model="tasksQuery" type="search" aria-label="搜索引入任务" placeholder="搜索评估集名称或 benchmark" />
      <select v-model="tasksStatus" aria-label="引入状态">
        <option value="">全部状态</option>
        <option value="queued">等待处理</option>
        <option value="running">运行中</option>
        <option value="succeeded">成功</option>
        <option value="failed">失败</option>
        <option value="cancelled">已取消</option>
      </select>
    </div>
    <p v-if="tasksError" class="notice warning">{{ tasksError }}</p>
    <ImportTaskTable
      :items="tasks"
      @cancel="(item) => (pendingAction = { type: 'cancel', item })"
      @retry="(item) => (pendingAction = { type: 'retry', item })"
    />
    <div v-if="tasksHasMore" class="footer-actions">
      <button class="button" type="button" :disabled="tasksLoading" @click="loadTasks(false)">加载更多</button>
    </div>
    <ConfirmActionPanel
      v-if="pendingAction"
      :action-label="pendingAction.type === 'cancel' ? '取消' : '重试'"
      :target-name="pendingAction.item.dataset.pretty_name"
      :target-id="pendingAction.item.id"
      :danger="pendingAction.type === 'cancel'"
      :busy="actionBusy"
      @confirm="confirmAction"
      @dismiss="pendingAction = null"
    />
    <p v-if="actionNotice" class="notice success" style="margin-top: 14px">{{ actionNotice }}</p>
  </section>
</template>

<style scoped>
.source-tabs {
  padding: 16px 20px 0;
}
.source-tabs :deep(.tabs) {
  margin-bottom: 0;
}
.import-layout {
  display: grid;
  grid-template-columns: minmax(280px, 1fr) minmax(0, 1.4fr);
  gap: 0 28px;
}
.import-layout > .form-section {
  padding-top: 16px;
  border-bottom: 0;
}
@media (max-width: 1100px) {
  .import-layout {
    grid-template-columns: 1fr;
  }
}
</style>

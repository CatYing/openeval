<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { ApiError } from "../api/client";
import { managementApi } from "../api/management";
import type {
  BenchmarkManagementDetail,
  BenchmarkManagementItem,
  BenchmarkSettingsInput,
  CheckResult,
  JudgeProfile,
  JudgeProfileInput,
  SandboxProfile,
  SandboxProfileInput,
} from "../api/management-types";
import BenchmarkSettingsPanel from "../components/BenchmarkSettingsPanel.vue";
import ConfirmActionPanel from "../components/ConfirmActionPanel.vue";
import JudgeProfileForm from "../components/JudgeProfileForm.vue";
import RequirementBadges from "../components/RequirementBadges.vue";
import SandboxProfileForm from "../components/SandboxProfileForm.vue";
import StatusBadge from "../components/StatusBadge.vue";
import Tabs from "../components/Tabs.vue";
import { DATASET_STATUS_LABELS, EVAL_TYPE_LABELS, checkResultText, formatNumber } from "../labels";

const route = useRoute();
const router = useRouter();

const PAGE_TABS = [
  { key: "benchmarks", label: "评估集" },
  { key: "judges", label: "裁判模型" },
  { key: "sandboxes", label: "沙箱服务" },
];
const TAB_KEYS = PAGE_TABS.map((tab) => tab.key);

const tab = ref(typeof route.query.tab === "string" && TAB_KEYS.includes(route.query.tab) ? route.query.tab : "benchmarks");
watch(tab, (value) => {
  void router.replace({ query: value === "benchmarks" ? {} : { tab: value } });
});

function errorText(exc: unknown): string {
  return exc instanceof ApiError ? `${exc.message}（${exc.code}）` : String(exc);
}

// 评估集 Tab
const evalscopeVersion = ref("");
const benchmarks = ref<BenchmarkManagementItem[]>([]);
const query = ref("");
const scoring = ref("");
const sandbox = ref("");
const enabledFilter = ref("");
const listError = ref<string | null>(null);
const selectedName = ref<string | null>(null);
const detail = ref<BenchmarkManagementDetail | null>(null);
const saving = ref(false);
const saveError = ref<string | null>(null);
const saveNotice = ref<string | null>(null);

async function loadBenchmarks(): Promise<void> {
  try {
    const page = await managementApi.listBenchmarks({
      query: query.value.trim(),
      scoring: scoring.value,
      sandbox: sandbox.value,
      enabled: enabledFilter.value,
    });
    evalscopeVersion.value = page.evalscope_version;
    benchmarks.value = page.items;
    listError.value = null;
  } catch (exc) {
    listError.value = errorText(exc);
  }
}

let debounce: ReturnType<typeof setTimeout> | null = null;
watch(query, () => {
  if (debounce) {
    clearTimeout(debounce);
  }
  debounce = setTimeout(() => void loadBenchmarks(), 300);
});
watch([scoring, sandbox, enabledFilter], () => void loadBenchmarks());

async function select(name: string): Promise<void> {
  selectedName.value = name;
  saveError.value = null;
  saveNotice.value = null;
  detail.value = await managementApi.getBenchmark(name);
}

async function saveSettings(payload: BenchmarkSettingsInput): Promise<void> {
  if (!selectedName.value) {
    return;
  }
  saving.value = true;
  saveError.value = null;
  try {
    detail.value = await managementApi.updateSettings(selectedName.value, payload);
    saveNotice.value = `已保存 ${detail.value.pretty_name} 的配置。`;
    await loadBenchmarks();
  } catch (exc) {
    saveError.value = errorText(exc);
  } finally {
    saving.value = false;
  }
}

const counts = computed(() => ({
  total: benchmarks.value.length,
  enabled: benchmarks.value.filter((item) => item.settings.enabled).length,
  imported: benchmarks.value.filter((item) => item.dataset?.status === "ready").length,
}));

// 批量允许 / 取消允许评估；允许要求满足开放条件，取消允许任意已允许的行都可以
const checkedNames = ref<Set<string>>(new Set());
const batchBusy = ref(false);
const batchNotice = ref<string | null>(null);
const batchFailed = ref(false);
const pendingBatchAction = ref<"enable" | "disable" | null>(null);

function rowCheckable(item: BenchmarkManagementItem): boolean {
  return item.can_enable || item.settings.enabled;
}

function checkboxTitle(item: BenchmarkManagementItem): string {
  return rowCheckable(item) ? "" : `缺少配置：${item.enable_blockers.join("；")}`;
}

function toggleCheck(item: BenchmarkManagementItem): void {
  const next = new Set(checkedNames.value);
  if (next.has(item.name)) {
    next.delete(item.name);
  } else {
    next.add(item.name);
  }
  checkedNames.value = next;
}

const checkableRows = computed(() => benchmarks.value.filter(rowCheckable));
const visibleCheckedCount = computed(() => benchmarks.value.filter((item) => checkedNames.value.has(item.name)).length);
const allChecked = computed(
  () => checkableRows.value.length > 0 && checkableRows.value.every((item) => checkedNames.value.has(item.name)),
);
const someChecked = computed(() => checkableRows.value.some((item) => checkedNames.value.has(item.name)));

function toggleAll(): void {
  const next = new Set(checkedNames.value);
  if (allChecked.value) {
    for (const item of checkableRows.value) {
      next.delete(item.name);
    }
  } else {
    for (const item of checkableRows.value) {
      next.add(item.name);
    }
  }
  checkedNames.value = next;
}

const enableTargets = computed(() =>
  benchmarks.value.filter((item) => checkedNames.value.has(item.name) && item.can_enable && !item.settings.enabled),
);
const disableTargets = computed(() =>
  benchmarks.value.filter((item) => checkedNames.value.has(item.name) && item.settings.enabled),
);
const batchTargets = computed(() =>
  pendingBatchAction.value === "enable" ? enableTargets.value : disableTargets.value,
);

function askBatch(action: "enable" | "disable"): void {
  if ((action === "enable" ? enableTargets.value : disableTargets.value).length === 0) {
    return;
  }
  pendingBatchAction.value = action;
}

async function runBatch(): Promise<void> {
  const action = pendingBatchAction.value;
  if (!action) {
    return;
  }
  const targets = action === "enable" ? enableTargets.value : disableTargets.value;
  batchBusy.value = true;
  const failures: string[] = [];
  for (const item of targets) {
    try {
      await managementApi.updateSettings(item.name, { enabled: action === "enable" });
    } catch (exc) {
      failures.push(`${item.pretty_name}：${errorText(exc)}`);
    }
  }
  batchBusy.value = false;
  pendingBatchAction.value = null;
  checkedNames.value = new Set();
  await loadBenchmarks();
  batchFailed.value = failures.length > 0;
  batchNotice.value = failures.length
    ? `已处理 ${targets.length - failures.length} 个，失败 ${failures.length} 个：${failures.join("；")}`
    : `已${action === "enable" ? "允许" : "取消允许"} ${targets.length} 个评估集。`;
}

// 裁判模型 Tab
const judges = ref<JudgeProfile[]>([]);
const judgeEditing = ref<JudgeProfile | null>(null);
const judgeFormOpen = ref(false);
const judgeBusy = ref(false);
const judgeError = ref<string | null>(null);
const judgeNotice = ref<string | null>(null);
const judgeChecks = ref<Record<string, CheckResult>>({});
const judgeDeleting = ref<JudgeProfile | null>(null);

async function loadJudges(): Promise<void> {
  judges.value = await managementApi.listJudgeProfiles();
}

function openJudgeForm(profile: JudgeProfile | null): void {
  judgeEditing.value = profile;
  judgeError.value = null;
  judgeFormOpen.value = true;
}

async function submitJudge(payload: JudgeProfileInput): Promise<void> {
  judgeBusy.value = true;
  judgeError.value = null;
  try {
    if (judgeEditing.value) {
      const update: Partial<JudgeProfileInput> = { ...payload };
      if (!payload.api_key) {
        delete update.api_key;
      }
      const saved = await managementApi.updateJudgeProfile(judgeEditing.value.id, update);
      judgeNotice.value = `已更新裁判模型 ${saved.name}。`;
    } else {
      const saved = await managementApi.createJudgeProfile(payload);
      judgeNotice.value = `已创建裁判模型 ${saved.name}。`;
    }
    judgeFormOpen.value = false;
    await loadJudges();
  } catch (exc) {
    judgeError.value = errorText(exc);
  } finally {
    judgeBusy.value = false;
  }
}

async function testJudge(profile: JudgeProfile): Promise<void> {
  judgeBusy.value = true;
  try {
    judgeChecks.value[profile.id] = await managementApi.testJudgeProfile(profile.id);
    await loadJudges();
  } catch (exc) {
    judgeNotice.value = `测试失败：${errorText(exc)}`;
  } finally {
    judgeBusy.value = false;
  }
}

async function deleteJudge(): Promise<void> {
  if (!judgeDeleting.value) {
    return;
  }
  judgeBusy.value = true;
  try {
    await managementApi.deleteJudgeProfile(judgeDeleting.value.id);
    judgeNotice.value = `已删除裁判模型 ${judgeDeleting.value.name}。`;
    judgeDeleting.value = null;
    await loadJudges();
  } catch (exc) {
    judgeNotice.value = `删除失败：${errorText(exc)}`;
  } finally {
    judgeBusy.value = false;
  }
}

// 沙箱服务 Tab
const sandboxes = ref<SandboxProfile[]>([]);
const sandboxEditing = ref<SandboxProfile | null>(null);
const sandboxFormOpen = ref(false);
const sandboxBusy = ref(false);
const sandboxError = ref<string | null>(null);
const sandboxNotice = ref<string | null>(null);
const sandboxChecks = ref<Record<string, CheckResult>>({});
const sandboxDeleting = ref<SandboxProfile | null>(null);

async function loadSandboxes(): Promise<void> {
  sandboxes.value = await managementApi.listSandboxProfiles();
}

function openSandboxForm(profile: SandboxProfile | null): void {
  sandboxEditing.value = profile;
  sandboxError.value = null;
  sandboxFormOpen.value = true;
}

async function submitSandbox(payload: SandboxProfileInput): Promise<void> {
  sandboxBusy.value = true;
  sandboxError.value = null;
  try {
    if (sandboxEditing.value) {
      const update: Partial<SandboxProfileInput> & { clear_check_url?: boolean; clear_pool_size?: boolean } = { ...payload };
      if (!payload.api_key) {
        delete update.api_key;
      }
      if (payload.check_url === null) {
        delete update.check_url;
        update.clear_check_url = true;
      }
      if (payload.pool_size === null) {
        delete update.pool_size;
        update.clear_pool_size = true;
      }
      const saved = await managementApi.updateSandboxProfile(sandboxEditing.value.id, update);
      sandboxNotice.value = `已更新沙箱服务 ${saved.name}。`;
    } else {
      const saved = await managementApi.createSandboxProfile(payload);
      sandboxNotice.value = `已创建沙箱服务 ${saved.name}。`;
    }
    sandboxFormOpen.value = false;
    await loadSandboxes();
  } catch (exc) {
    sandboxError.value = errorText(exc);
  } finally {
    sandboxBusy.value = false;
  }
}

async function checkSandbox(profile: SandboxProfile): Promise<void> {
  sandboxBusy.value = true;
  try {
    sandboxChecks.value[profile.id] = await managementApi.checkSandboxProfile(profile.id);
    await loadSandboxes();
  } catch (exc) {
    sandboxNotice.value = `检查失败：${errorText(exc)}`;
  } finally {
    sandboxBusy.value = false;
  }
}

async function deleteSandbox(): Promise<void> {
  if (!sandboxDeleting.value) {
    return;
  }
  sandboxBusy.value = true;
  try {
    await managementApi.deleteSandboxProfile(sandboxDeleting.value.id);
    sandboxNotice.value = `已删除沙箱服务 ${sandboxDeleting.value.name}。`;
    sandboxDeleting.value = null;
    await loadSandboxes();
  } catch (exc) {
    sandboxNotice.value = `删除失败：${errorText(exc)}`;
  } finally {
    sandboxBusy.value = false;
  }
}

onMounted(async () => {
  await Promise.all([loadBenchmarks(), loadJudges(), loadSandboxes()]);
});
</script>

<template>
  <header class="page-head">
    <div>
      <h1>评估集管理</h1>
      <p>维护平台支持的 EvalScope LLM 评估集，以及评估时使用的裁判模型与沙箱服务。</p>
    </div>
  </header>

  <Tabs v-model="tab" :tabs="PAGE_TABS" label="评估集管理" />

  <section v-show="tab === 'benchmarks'" role="tabpanel" aria-label="评估集">
    <div class="toolbar" style="grid-template-columns: minmax(220px, 1.4fr) repeat(3, minmax(150px, 0.6fr))">
      <input v-model="query" type="search" aria-label="搜索评估集" placeholder="搜索名称、benchmark 或标签" />
      <select v-model="scoring" aria-label="判分方式">
        <option value="">全部判分方式</option>
        <option value="rule_default">规则判分</option>
        <option value="judge_default">默认裁判</option>
        <option value="judge_only">必须裁判</option>
      </select>
      <select v-model="sandbox" aria-label="沙箱">
        <option value="">全部沙箱要求</option>
        <option value="none">无需沙箱</option>
        <option value="optional">沙箱可选</option>
        <option value="required">沙箱必需</option>
      </select>
      <select v-model="enabledFilter" aria-label="评估状态">
        <option value="">全部评估状态</option>
        <option value="true">已允许评估</option>
        <option value="false">未允许评估</option>
      </select>
    </div>
    <p class="muted" style="margin: -8px 0 14px">
      EvalScope {{ evalscopeVersion || "—" }} · 共 {{ counts.total }} 个 LLM 评估集，已允许评估 {{ counts.enabled }} 个，已引入 {{ counts.imported }} 个
    </p>
    <p v-if="listError" class="notice warning">{{ listError }}</p>
    <div class="manage-batch">
      <span class="muted">当前列表已选 {{ visibleCheckedCount }} 个</span>
      <div class="inline-actions">
        <button
          class="button small"
          type="button"
          :disabled="batchBusy || enableTargets.length === 0"
          @click="askBatch('enable')"
        >
          批量允许评估（{{ enableTargets.length }}）
        </button>
        <button
          class="button small"
          type="button"
          :disabled="batchBusy || disableTargets.length === 0"
          @click="askBatch('disable')"
        >
          批量取消允许（{{ disableTargets.length }}）
        </button>
      </div>
    </div>
    <p v-if="batchNotice" class="notice" :class="batchFailed ? 'warning' : 'success'" style="margin-bottom: 14px">
      {{ batchNotice }}
    </p>
    <ConfirmActionPanel
      v-if="pendingBatchAction"
      :action-label="pendingBatchAction === 'enable' ? '批量允许评估' : '批量取消允许'"
      subject=""
      :target-name="`选中的 ${batchTargets.length} 个评估集`"
      :target-id="batchTargets.map((item) => item.pretty_name).join('、')"
      :busy="batchBusy"
      @confirm="runBatch"
      @dismiss="pendingBatchAction = null"
    />
    <div class="manage-layout">
      <div class="table-wrap" tabindex="0" aria-label="评估集列表">
        <table>
          <thead>
            <tr>
              <th class="check-col">
                <input
                  type="checkbox"
                  aria-label="全选可操作行"
                  :checked="allChecked"
                  :indeterminate.prop="someChecked && !allChecked"
                  :disabled="checkableRows.length === 0"
                  @change="toggleAll"
                />
              </th>
              <th>评估集</th>
              <th>样本数</th>
              <th>要求</th>
              <th>默认配置</th>
              <th>可评估</th>
              <th>引入状态</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="benchmarks.length === 0"><td colspan="7" class="muted">没有匹配的评估集。</td></tr>
            <tr
              v-for="item in benchmarks"
              :key="item.name"
              class="manage-row"
              :class="{ active: item.name === selectedName }"
              :data-benchmark="item.name"
              @click="select(item.name)"
            >
              <td class="check-col">
                <input
                  type="checkbox"
                  :aria-label="`选择 ${item.pretty_name}`"
                  :checked="checkedNames.has(item.name)"
                  :disabled="!rowCheckable(item)"
                  :title="checkboxTitle(item)"
                  @click.stop
                  @change="toggleCheck(item)"
                />
              </td>
              <td>
                <strong>{{ item.pretty_name }}</strong>
                <span class="table-subtitle">{{ item.name }}<template v-if="item.tags.length"> · {{ item.tags.join(", ") }}</template></span>
              </td>
              <td>{{ formatNumber(item.sample_count) }}</td>
              <td>
                <RequirementBadges
                  :scoring-policy="item.requirements.scoring_policy"
                  :sandbox-mode="item.requirements.sandbox_mode"
                  :pip-requirements="item.requirements.pip_requirements"
                  :snapshot-compatible="item.requirements.snapshot_compatible"
                  compact
                />
              </td>
              <td>
                <span class="table-subtitle" style="margin-top: 0">裁判：{{ item.settings.judge_profile?.name ?? "未设置" }}</span>
                <span v-if="item.requirements.sandbox_mode !== 'none'" class="table-subtitle">沙箱：{{ item.settings.sandbox_profile?.name ?? "未设置" }}</span>
              </td>
              <td>
                <StatusBadge v-if="item.settings.enabled" label="已允许" tone="success" />
                <StatusBadge v-else-if="item.can_enable" label="未允许" tone="neutral" />
                <StatusBadge v-else label="缺少配置" tone="failed" />
              </td>
              <td>
                <StatusBadge v-if="item.dataset" :label="DATASET_STATUS_LABELS[item.dataset.status].label" :tone="DATASET_STATUS_LABELS[item.dataset.status].tone" />
                <span v-else class="muted">未引入</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="manage-panel">
        <p v-if="saveNotice" class="notice success" style="margin-bottom: 14px">{{ saveNotice }}</p>
        <BenchmarkSettingsPanel
          v-if="detail"
          :detail="detail"
          :judge-profiles="judges"
          :sandbox-profiles="sandboxes"
          :busy="saving"
          :error="saveError"
          @save="saveSettings"
        />
        <div v-else class="card card-body"><p class="muted" style="margin: 0">点击左侧评估集查看登记信息并修改配置。</p></div>
      </div>
    </div>
  </section>

  <section v-show="tab === 'judges'" role="tabpanel" aria-label="裁判模型">
    <div class="section-head" style="margin-bottom: 14px">
      <div><p class="muted" style="margin: 0">裁判模型用于需要大模型判分的评估集，凭据只写入 Kubernetes Secret。</p></div>
      <button class="button primary" type="button" @click="openJudgeForm(null)">新建裁判模型</button>
    </div>
    <p v-if="judgeNotice" class="notice success" style="margin-bottom: 14px">{{ judgeNotice }}</p>
    <JudgeProfileForm v-if="judgeFormOpen" :key="judgeEditing?.id ?? 'new'" :initial="judgeEditing" :busy="judgeBusy" :error="judgeError" @submit="submitJudge" @cancel="judgeFormOpen = false" />
    <ConfirmActionPanel
      v-if="judgeDeleting"
      action-label="删除"
      subject="裁判模型"
      :target-name="judgeDeleting.name"
      :target-id="judgeDeleting.id"
      danger
      :busy="judgeBusy"
      @confirm="deleteJudge"
      @dismiss="judgeDeleting = null"
    />
    <div class="table-wrap" tabindex="0" aria-label="裁判模型列表" style="margin-top: 14px">
      <table>
        <thead>
          <tr><th>名称</th><th>模型</th><th>Base URL</th><th>API Key</th><th>最近测试</th><th>操作</th></tr>
        </thead>
        <tbody>
          <tr v-if="judges.length === 0"><td colspan="6" class="muted">还没有裁判模型。</td></tr>
          <tr v-for="profile in judges" :key="profile.id" :data-judge-id="profile.id">
            <td><strong>{{ profile.name }}</strong></td>
            <td>{{ profile.model_id }}<span class="table-subtitle">{{ EVAL_TYPE_LABELS[profile.eval_type] ?? profile.eval_type }}</span></td>
            <td class="truncate" style="max-width: 260px">{{ profile.base_url }}</td>
            <td>{{ profile.api_key_configured ? "已配置" : "未配置" }}</td>
            <td>
              <StatusBadge v-if="profile.last_test_ok !== null" :label="profile.last_test_ok ? '成功' : '失败'" :tone="profile.last_test_ok ? 'success' : 'failed'" />
              <span class="table-subtitle">{{ checkResultText(profile.last_test_ok, profile.last_test_message, profile.last_test_at) }}</span>
              <span v-if="judgeChecks[profile.id]" class="table-subtitle">本次耗时 {{ judgeChecks[profile.id]!.latency_ms }} 毫秒</span>
            </td>
            <td>
              <div class="inline-actions">
                <button class="button small" type="button" :disabled="judgeBusy" @click="testJudge(profile)">测试连接</button>
                <button class="text-link" type="button" @click="openJudgeForm(profile)">编辑</button>
                <button class="text-link" type="button" @click="judgeDeleting = profile">删除</button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>

  <section v-show="tab === 'sandboxes'" role="tabpanel" aria-label="沙箱服务">
    <div class="section-head" style="margin-bottom: 14px">
      <div><p class="muted" style="margin: 0">沙箱服务是远程 ms-enclave server，代码类评估集在其中执行模型生成的代码。</p></div>
      <button class="button primary" type="button" @click="openSandboxForm(null)">新建沙箱服务</button>
    </div>
    <p v-if="sandboxNotice" class="notice success" style="margin-bottom: 14px">{{ sandboxNotice }}</p>
    <SandboxProfileForm v-if="sandboxFormOpen" :key="sandboxEditing?.id ?? 'new'" :initial="sandboxEditing" :busy="sandboxBusy" :error="sandboxError" @submit="submitSandbox" @cancel="sandboxFormOpen = false" />
    <ConfirmActionPanel
      v-if="sandboxDeleting"
      action-label="删除"
      subject="沙箱服务"
      :target-name="sandboxDeleting.name"
      :target-id="sandboxDeleting.id"
      danger
      :busy="sandboxBusy"
      @confirm="deleteSandbox"
      @dismiss="sandboxDeleting = null"
    />
    <div class="table-wrap" tabindex="0" aria-label="沙箱服务列表" style="margin-top: 14px">
      <table>
        <thead>
          <tr><th>名称</th><th>引擎</th><th>地址</th><th>超时 / 池大小</th><th>最近检查</th><th>操作</th></tr>
        </thead>
        <tbody>
          <tr v-if="sandboxes.length === 0"><td colspan="6" class="muted">还没有沙箱服务。</td></tr>
          <tr v-for="profile in sandboxes" :key="profile.id" :data-sandbox-id="profile.id">
            <td><strong>{{ profile.name }}</strong></td>
            <td>{{ profile.engine }}</td>
            <td>
              {{ profile.base_url }}
              <span v-if="profile.check_url" class="table-subtitle">检查地址 {{ profile.check_url }}</span>
            </td>
            <td>{{ profile.request_timeout }} 秒 / {{ profile.pool_size ?? "跟随并发数" }}</td>
            <td>
              <StatusBadge v-if="profile.last_check_ok !== null" :label="profile.last_check_ok ? '健康' : '异常'" :tone="profile.last_check_ok ? 'success' : 'failed'" />
              <span class="table-subtitle">{{ checkResultText(profile.last_check_ok, profile.last_check_message, profile.last_check_at) }}</span>
              <span v-if="sandboxChecks[profile.id]" class="table-subtitle">本次耗时 {{ sandboxChecks[profile.id]!.latency_ms }} 毫秒</span>
            </td>
            <td>
              <div class="inline-actions">
                <button class="button small" type="button" :disabled="sandboxBusy" @click="checkSandbox(profile)">健康检查</button>
                <button class="text-link" type="button" @click="openSandboxForm(profile)">编辑</button>
                <button class="text-link" type="button" @click="sandboxDeleting = profile">删除</button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>

<style scoped>
.manage-layout {
  display: grid;
  grid-template-columns: minmax(0, 1.3fr) minmax(360px, 1fr);
  gap: 18px;
  align-items: start;
}
.manage-row {
  cursor: pointer;
}
.manage-row.active td {
  background: var(--primary-soft);
}
/* 左侧列表与右侧配置面板各自独立滚动，避免面板底部只能靠滚完整张列表才能看到 */
.manage-layout .table-wrap {
  max-height: max(360px, calc(100vh - 320px));
  overflow-y: auto;
}
.manage-panel {
  position: sticky;
  top: 16px;
  max-height: calc(100vh - 32px);
  overflow-y: auto;
}
.manage-batch {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 14px;
  padding: 8px 12px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--surface);
}
.check-col {
  width: 40px;
}
.check-col input[type="checkbox"] {
  width: 16px;
  min-height: 16px;
  margin: 0;
}
@media (max-width: 1200px) {
  .manage-layout {
    grid-template-columns: 1fr;
  }
  .manage-layout .table-wrap {
    max-height: none;
    overflow-y: visible;
  }
  .manage-panel {
    position: static;
    max-height: none;
    overflow-y: visible;
  }
}
</style>

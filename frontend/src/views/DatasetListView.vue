<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { RouterLink } from "vue-router";
import { datasetsApi } from "../api/datasets";
import type { DatasetSummary } from "../api/types";
import { primaryCapabilityOf, secondaryCapabilitiesOf } from "../capabilities";
import StatusBadge from "../components/StatusBadge.vue";
import TagList from "../components/TagList.vue";
import { usePolling } from "../composables/usePolling";
import { DATASET_STATUS_LABELS, formatNumber, hubLabel, subjectLabel } from "../labels";

type DatasetWithCapability = DatasetSummary & { primary: string; secondaries: string[] };

const PAGE_SIZE = 30;

const allItems = ref<DatasetSummary[]>([]);
const query = ref("");
const tag = ref("");
const status = ref("");
const evaluation = ref("");
const subject = ref("");
const primary = ref("");
const secondary = ref("");
const loading = ref(false);
const error = ref<string | null>(null);

// 筛选项数量在页面内联动计算，需要一次取回全部评估集
async function loadAll(): Promise<void> {
  loading.value = true;
  try {
    const collected: DatasetSummary[] = [];
    let cursor: string | null = null;
    do {
      const page = await datasetsApi.list({ cursor, limit: 100 });
      collected.push(...page.items);
      cursor = page.next_cursor;
    } while (cursor);
    allItems.value = collected;
    error.value = null;
  } catch (exc) {
    error.value = exc instanceof Error ? exc.message : String(exc);
  } finally {
    loading.value = false;
  }
}

onMounted(() => void loadAll());

function matchesQuery(item: DatasetSummary): boolean {
  const needle = query.value.trim().toLowerCase();
  return (
    !needle ||
    item.pretty_name.toLowerCase().includes(needle) ||
    item.benchmark_name.toLowerCase().includes(needle) ||
    item.description.toLowerCase().includes(needle)
  );
}

function matchesTag(item: DatasetSummary): boolean {
  return !tag.value || item.tags.includes(tag.value);
}

function matchesStatus(item: DatasetSummary): boolean {
  return !status.value || item.status === status.value;
}

function matchesEvaluation(item: DatasetSummary): boolean {
  return evaluation.value === "" || String(item.evaluation_enabled) === evaluation.value;
}

function matchesSubject(item: DatasetSummary): boolean {
  return subject.value === "" || item.category === subject.value;
}

function matchesPrimary(item: DatasetWithCapability): boolean {
  return primary.value === "" || item.primary === primary.value;
}

function matchesSecondary(item: DatasetWithCapability): boolean {
  return secondary.value === "" || item.secondaries.includes(secondary.value);
}

// 一级/次级能力在页面内标注，与筛选一起计算
const enriched = computed<DatasetWithCapability[]>(() =>
  allItems.value.map((item) => {
    const capability = primaryCapabilityOf(item.benchmark_name, item.tags);
    return {
      ...item,
      primary: capability,
      secondaries: secondaryCapabilitiesOf(item.benchmark_name, item.tags, capability),
    };
  }),
);

// 默认排序：可发起评估的排在未开放评估前面；组内按已引入、引入中、引入失败的先后，相同条件的保持后端返回顺序
const STATUS_ORDER: Record<string, number> = { ready: 0, importing: 1, failed: 2 };

function defaultRank(item: DatasetSummary): number {
  return (item.evaluation_enabled ? 0 : 100) + (STATUS_ORDER[item.status] ?? 3);
}

const filtered = computed(() =>
  enriched.value
    .filter(
      (item) =>
        matchesQuery(item) &&
        matchesTag(item) &&
        matchesStatus(item) &&
        matchesEvaluation(item) &&
        matchesSubject(item) &&
        matchesPrimary(item) &&
        matchesSecondary(item),
    )
    .sort((a, b) => defaultRank(a) - defaultRank(b)),
);

// 每个筛选项的数量按其余筛选条件计算，选中的条件本身不参与
function baseFor(exclude: "tag" | "status" | "evaluation" | "subject" | "primary" | "secondary"): DatasetWithCapability[] {
  return enriched.value.filter(
    (item) =>
      matchesQuery(item) &&
      (exclude === "tag" || matchesTag(item)) &&
      (exclude === "status" || matchesStatus(item)) &&
      (exclude === "evaluation" || matchesEvaluation(item)) &&
      (exclude === "subject" || matchesSubject(item)) &&
      (exclude === "primary" || matchesPrimary(item)) &&
      (exclude === "secondary" || matchesSecondary(item)),
  );
}

// 子选项按数量从大到小排序，数量相同的保持原有顺序
const tagOptions = computed(() => {
  const counts = new Map<string, number>();
  for (const item of baseFor("tag")) {
    for (const name of item.tags) {
      counts.set(name, (counts.get(name) ?? 0) + 1);
    }
  }
  return [...new Set(allItems.value.flatMap((item) => item.tags))]
    .map((name) => ({ name, count: counts.get(name) ?? 0 }))
    .sort((a, b) => b.count - a.count || a.name.localeCompare(b.name));
});

const statusOptions = computed(() => {
  const options = [
    { value: "ready", label: "已引入", count: statusCounts.value.ready },
    { value: "importing", label: "引入中", count: statusCounts.value.importing },
    { value: "failed", label: "引入失败", count: statusCounts.value.failed },
  ];
  return [...options].sort((a, b) => b.count - a.count);
});

const evaluationOptions = computed(() => {
  const options = [
    { value: "true", label: "可发起评估", count: evaluationCounts.value.enabled },
    { value: "false", label: "未开放评估", count: evaluationCounts.value.disabled },
  ];
  return [...options].sort((a, b) => b.count - a.count);
});

// 评测对象选项按数据里实际出现的类别生成，数量为 0 的不显示（当前选中的除外）
const subjectOptions = computed(() => {
  const counts = new Map<string, number>();
  for (const item of baseFor("subject")) {
    if (item.category) {
      counts.set(item.category, (counts.get(item.category) ?? 0) + 1);
    }
  }
  const present = new Set(
    allItems.value.map((item) => item.category).filter((value): value is string => Boolean(value)),
  );
  return [...present]
    .map((value) => ({ value, count: counts.get(value) ?? 0 }))
    .filter((option) => option.count > 0 || option.value === subject.value)
    .sort((a, b) => b.count - a.count);
});

const primaryOptions = computed(() => {
  const counts = new Map<string, number>();
  for (const item of baseFor("primary")) {
    if (item.primary) {
      counts.set(item.primary, (counts.get(item.primary) ?? 0) + 1);
    }
  }
  const present = new Set(enriched.value.map((item) => item.primary).filter(Boolean));
  return [...present]
    .map((value) => ({ value, count: counts.get(value) ?? 0 }))
    .filter((option) => option.count > 0 || option.value === primary.value)
    .sort((a, b) => b.count - a.count);
});

const secondaryOptions = computed(() => {
  const counts = new Map<string, number>();
  for (const item of baseFor("secondary")) {
    for (const value of item.secondaries) {
      counts.set(value, (counts.get(value) ?? 0) + 1);
    }
  }
  const present = new Set(enriched.value.flatMap((item) => item.secondaries));
  return [...present]
    .map((value) => ({ value, count: counts.get(value) ?? 0 }))
    .filter((option) => option.count > 0 || option.value === secondary.value)
    .sort((a, b) => b.count - a.count);
});

const statusCounts = computed(() => {
  const base = baseFor("status");
  return {
    importing: base.filter((item) => item.status === "importing").length,
    ready: base.filter((item) => item.status === "ready").length,
    failed: base.filter((item) => item.status === "failed").length,
  };
});

const evaluationCounts = computed(() => {
  const base = baseFor("evaluation");
  return {
    enabled: base.filter((item) => item.evaluation_enabled).length,
    disabled: base.filter((item) => !item.evaluation_enabled).length,
  };
});

const page = ref(1);
const pageCount = computed(() => Math.max(1, Math.ceil(filtered.value.length / PAGE_SIZE)));
const pageItems = computed(() => filtered.value.slice((page.value - 1) * PAGE_SIZE, page.value * PAGE_SIZE));

watch([query, tag, status, evaluation, subject, primary, secondary], () => {
  page.value = 1;
});
// 数据刷新后结果变少时收敛到最后一页
watch(pageCount, (count) => {
  if (page.value > count) {
    page.value = count;
  }
});

const hasActiveFilters = computed(
  () =>
    Boolean(query.value.trim()) ||
    Boolean(tag.value) ||
    Boolean(status.value) ||
    Boolean(evaluation.value) ||
    Boolean(subject.value) ||
    Boolean(primary.value) ||
    Boolean(secondary.value),
);

function resetFilters(): void {
  query.value = "";
  tag.value = "";
  status.value = "";
  evaluation.value = "";
  subject.value = "";
  primary.value = "";
  secondary.value = "";
  page.value = 1;
}

const importing = computed(() => allItems.value.some((item) => item.status === "importing"));
usePolling(() => loadAll(), importing);

// 卡片只显示简介正文的第一行，跳过标题与空行
function firstLine(text: string): string {
  const line = text
    .split("\n")
    .map((part) => part.trim())
    .find((part) => part && !part.startsWith("#") && !part.startsWith("|"));
  return line ?? "";
}
</script>

<template>
  <header class="page-head">
    <div>
      <h1>
        全部评估集
        <span class="result-count">{{ loading ? "…" : `${filtered.length} 个结果` }}</span>
      </h1>
      <p>查看已经引入的评估集、样本规模与引入状态；可发起评估的排在未开放评估前面，组内按已引入、引入中、引入失败的先后；浅色的尚未在评估集管理中允许发起评估。</p>
    </div>
    <div class="actions">
      <RouterLink class="button" to="/datasets/manage">评估集管理</RouterLink>
      <RouterLink class="button primary" to="/datasets/import">引入评估集</RouterLink>
    </div>
  </header>

  <section
    class="toolbar"
    style="grid-template-columns: minmax(200px, 1.25fr) auto repeat(6, minmax(112px, 0.62fr))"
    aria-label="筛选评估集"
  >
    <input v-model="query" aria-label="搜索评估集" type="search" placeholder="搜索名称、benchmark 或简介" />
    <button class="button" type="button" :disabled="!hasActiveFilters" @click="resetFilters">重置筛选</button>
    <select v-model="subject" aria-label="评测对象">
      <option value="">全部评测对象</option>
      <option v-for="item in subjectOptions" :key="item.value" :value="item.value">
        {{ subjectLabel(item.value) }}（{{ item.count }}）
      </option>
    </select>
    <select v-model="primary" aria-label="一级能力">
      <option value="">全部一级能力</option>
      <option v-for="item in primaryOptions" :key="item.value" :value="item.value">
        {{ item.value }}（{{ item.count }}）
      </option>
    </select>
    <select v-model="secondary" aria-label="次级能力">
      <option value="">全部次级能力</option>
      <option v-for="item in secondaryOptions" :key="item.value" :value="item.value">
        {{ item.value }}（{{ item.count }}）
      </option>
    </select>
    <select v-model="tag" aria-label="自定义Tag">
      <option value="">全部自定义Tag</option>
      <option v-for="item in tagOptions" :key="item.name" :value="item.name">{{ item.name }}（{{ item.count }}）</option>
    </select>
    <select v-model="status" aria-label="引入状态">
      <option value="">全部引入状态</option>
      <option v-for="item in statusOptions" :key="item.value" :value="item.value">{{ item.label }}（{{ item.count }}）</option>
    </select>
    <select v-model="evaluation" aria-label="评估状态">
      <option value="">全部评估状态</option>
      <option v-for="item in evaluationOptions" :key="item.value" :value="item.value">
        {{ item.label }}（{{ item.count }}）
      </option>
    </select>
  </section>

  <p v-if="error" class="notice warning">{{ error }}</p>

  <section class="grid three" aria-label="评估集列表">
    <article
      v-for="item in pageItems"
      :key="item.id"
      class="card catalog-card"
      :class="{ dimmed: !item.evaluation_enabled }"
      :title="item.evaluation_enabled ? '' : '尚未在评估集管理中允许发起评估'"
    >
      <h2>
        <RouterLink :to="`/datasets/${item.id}`">{{ item.pretty_name }}</RouterLink>
        <span v-if="item.category" class="subject-badge">{{ subjectLabel(item.category) }}</span>
        <span v-if="item.primary" class="capability-badge">{{ item.primary }}</span>
      </h2>
      <div class="versions" :title="item.source_dataset_id">
        {{ item.benchmark_name }} · {{ hubLabel(item.dataset_hub) }} · {{ formatNumber(item.sample_count) }} 样本
      </div>
      <p class="description" :title="firstLine(item.description)">{{ firstLine(item.description) }}</p>
      <TagList :tags="item.tags" />
      <RouterLink class="card-link" :to="`/datasets/${item.id}`">
        <span class="card-badges">
          <StatusBadge :label="DATASET_STATUS_LABELS[item.status].label" :tone="DATASET_STATUS_LABELS[item.status].tone" />
          <StatusBadge v-if="item.evaluation_enabled" label="可发起评估" tone="success" />
          <StatusBadge v-else label="未开放评估" tone="neutral" />
        </span>
        <span>查看详情 →</span>
      </RouterLink>
    </article>
    <p v-if="!loading && allItems.length === 0" class="muted">还没有引入任何评估集。</p>
    <p v-else-if="!loading && filtered.length === 0" class="muted">没有符合筛选条件的评估集。</p>
  </section>

  <div v-if="pageCount > 1" class="pagination">
    <span>第 {{ page }} / {{ pageCount }} 页</span>
    <div class="pagination-buttons">
      <button class="button small" type="button" :disabled="page <= 1" @click="page -= 1">上一页</button>
      <button
        v-for="n in pageCount"
        :key="n"
        class="button small"
        type="button"
        :aria-current="n === page ? 'page' : undefined"
        @click="page = n"
      >
        {{ n }}
      </button>
      <button class="button small" type="button" :disabled="page >= pageCount" @click="page += 1">下一页</button>
    </div>
  </div>
</template>

<style scoped>
/* 未允许发起评估的评估集用浅色表示，悬停时恢复以便阅读 */
.catalog-card.dimmed {
  opacity: 0.55;
  transition: opacity 0.15s ease;
}
.catalog-card.dimmed:hover {
  opacity: 1;
}
.card-badges {
  display: inline-flex;
  gap: 6px;
  flex-wrap: wrap;
}
.catalog-card h2 {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
</style>

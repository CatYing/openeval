<script setup lang="ts">
import { reactive } from "vue";
import { RouterLink } from "vue-router";
import type { DatasetImportItem } from "../api/types";
import { IMPORT_STAGE_LABELS, IMPORT_STATUS_LABELS, formatDateTime, hubLabel } from "../labels";
import ImportLogPanel from "./ImportLogPanel.vue";
import StatusBadge from "./StatusBadge.vue";

defineProps<{ items: DatasetImportItem[] }>();
const emit = defineEmits<{ cancel: [item: DatasetImportItem]; retry: [item: DatasetImportItem] }>();

// 日志面板只在展开后才挂载并开始读取
const openedLogs = reactive<Record<string, boolean>>({});

function toggleLogs(importId: string, event: Event): void {
  openedLogs[importId] = (event.target as HTMLDetailsElement).open;
}

function progressText(item: DatasetImportItem): string {
  if (!item.stage) {
    return "";
  }
  const stage = IMPORT_STAGE_LABELS[item.stage];
  if (item.progress && item.progress.total) {
    return `${stage} ${item.progress.processed} / ${item.progress.total}${item.progress.unit ? ` ${item.progress.unit}` : ""}`;
  }
  // 下载阶段没有总量可对照，只显示已下载规模
  if (item.progress?.processed && item.progress.unit) {
    return `${stage} ${item.progress.processed} ${item.progress.unit}`;
  }
  return stage;
}

function isActive(item: DatasetImportItem): boolean {
  return item.status === "queued" || item.status === "running";
}
</script>

<template>
  <div class="table-wrap" tabindex="0" aria-label="引入任务列表">
    <table>
      <thead>
        <tr>
          <th>评估集</th>
          <th>来源</th>
          <th>阶段</th>
          <th>状态</th>
          <th>创建时间</th>
          <th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="items.length === 0">
          <td colspan="6" class="muted">暂无引入任务</td>
        </tr>
        <tr v-for="item in items" :key="item.id" :data-import-id="item.id">
          <td>
            <RouterLink class="table-title" :to="`/datasets/${item.dataset.id}`">{{ item.dataset.pretty_name }}</RouterLink>
            <span class="table-subtitle">{{ item.dataset.benchmark_name }}</span>
            <details v-if="item.error" class="panel" style="margin-top: 8px">
              <summary>查看错误</summary>
              <div class="panel-content muted">{{ item.error.code }}：{{ item.error.message }}</div>
            </details>
          </td>
          <td>
            {{ hubLabel(item.dataset.dataset_hub) }}
            <span class="table-subtitle">{{ item.dataset.source_dataset_id }}</span>
          </td>
          <td>
            <span v-if="item.stage">{{ progressText(item) }}</span>
            <span v-else class="muted">—</span>
          </td>
          <td>
            <StatusBadge :label="IMPORT_STATUS_LABELS[item.status].label" :tone="IMPORT_STATUS_LABELS[item.status].tone" />
          </td>
          <td>{{ formatDateTime(item.created_at) }}</td>
          <td>
            <div class="inline-actions">
              <button v-if="item.can_cancel" class="button small danger" type="button" @click="emit('cancel', item)">
                取消
              </button>
              <button v-if="item.can_retry" class="button small" type="button" @click="emit('retry', item)">重试</button>
              <details @toggle="toggleLogs(item.id, $event)">
                <summary class="text-link">日志</summary>
                <ImportLogPanel v-if="openedLogs[item.id]" :import-id="item.id" :active="isActive(item)" />
              </details>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

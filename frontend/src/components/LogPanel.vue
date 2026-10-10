<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { formatDateTime } from "../labels";

export interface LogLine {
  sequence: number;
  occurred_at: string;
  level: string;
  stage?: string | null;
  source?: string | null;
  message: string;
}

const props = defineProps<{
  loadLogs: (afterSequence: number) => Promise<{ items: LogLine[] }>;
  active: boolean;
  stageLabel?: (stage: string) => string;
}>();

const logs = ref<LogLine[]>([]);
const error = ref<string | null>(null);
// 鼠标停在日志区时暂停刷新，避免翻看内容时被新日志打断；移开后立即补读
const hovering = ref(false);
let timer: ReturnType<typeof setInterval> | null = null;

async function load(): Promise<void> {
  const after = logs.value.length ? logs.value[logs.value.length - 1]!.sequence : 0;
  try {
    const page = await props.loadLogs(after);
    if (page.items.length) {
      logs.value = [...logs.value, ...page.items];
    }
    error.value = null;
  } catch (exc) {
    error.value = exc instanceof Error ? exc.message : String(exc);
  }
}

function stop(): void {
  if (timer !== null) {
    clearInterval(timer);
    timer = null;
  }
}

function sync(): void {
  stop();
  if (props.active) {
    timer = setInterval(() => {
      if (!hovering.value) {
        void load();
      }
    }, 3000);
  }
}

function enter(): void {
  hovering.value = true;
}

function leave(): void {
  hovering.value = false;
  if (props.active) {
    void load();
  }
}

onMounted(async () => {
  await load();
  sync();
});
watch(() => props.active, sync);
watch(
  () => props.loadLogs,
  async () => {
    logs.value = [];
    await load();
    sync();
  },
);
onBeforeUnmount(stop);

const paused = computed(() => props.active && hovering.value);
const lines = computed(() =>
  logs.value.map((item) => {
    const stage = item.stage ? `${props.stageLabel ? props.stageLabel(item.stage) : item.stage} · ` : "";
    const source = item.source ? `[${item.source}] ` : "";
    return {
      key: item.sequence,
      text: `${formatDateTime(item.occurred_at)} ${source}[${item.level}] ${stage}${item.message}`,
      level: item.level,
    };
  }),
);
</script>

<template>
  <div class="log-wrap">
    <span v-if="paused" class="log-paused" data-log-paused>已暂停刷新，鼠标移开后继续</span>
    <div class="log-view" aria-label="日志" @mouseenter="enter" @mouseleave="leave">
      <p v-if="error" class="notice warning">日志读取失败：{{ error }}</p>
      <p v-else-if="lines.length === 0" class="muted">暂无日志</p>
      <div v-for="line in lines" :key="line.key" :class="{ 'log-error': line.level === 'error' }">{{ line.text }}</div>
    </div>
  </div>
</template>

<style scoped>
.log-wrap {
  position: relative;
}
.log-paused {
  position: absolute;
  top: 8px;
  right: 16px;
  padding: 3px 10px;
  color: var(--muted);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 999px;
  font-size: 12px;
}
.log-error {
  color: var(--red);
}
</style>

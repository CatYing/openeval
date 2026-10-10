<script setup lang="ts">
import { importsApi } from "../api/datasets";
import type { ImportStage } from "../api/types";
import { IMPORT_STAGE_LABELS } from "../labels";
import LogPanel from "./LogPanel.vue";

const props = defineProps<{ importId: string; active: boolean }>();

const loadLogs = (afterSequence: number) => importsApi.logs(props.importId, afterSequence);
const stageLabel = (stage: string) => IMPORT_STAGE_LABELS[stage as ImportStage] ?? stage;
</script>

<template>
  <LogPanel :load-logs="loadLogs" :active="active" :stage-label="stageLabel" />
</template>

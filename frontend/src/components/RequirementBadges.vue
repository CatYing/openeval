<script setup lang="ts">
import type { SandboxMode, ScoringPolicy } from "../api/management-types";
import { SANDBOX_MODE_LABELS, SCORING_LABELS } from "../labels";
import StatusBadge from "./StatusBadge.vue";

defineProps<{
  scoringPolicy: ScoringPolicy;
  sandboxMode: SandboxMode;
  pipRequirements: string[];
  snapshotCompatible: boolean;
  compact?: boolean;
}>();
</script>

<template>
  <span class="requirement-badges">
    <StatusBadge :label="SCORING_LABELS[scoringPolicy].label" :tone="SCORING_LABELS[scoringPolicy].tone" />
    <StatusBadge v-if="sandboxMode !== 'none' || !compact" :label="SANDBOX_MODE_LABELS[sandboxMode].label" :tone="SANDBOX_MODE_LABELS[sandboxMode].tone" />
    <StatusBadge v-if="pipRequirements.length" :label="`${pipRequirements.length} 个额外依赖`" tone="neutral" />
    <StatusBadge v-if="!snapshotCompatible" label="不支持快照" tone="failed" />
  </span>
</template>

<style scoped>
.requirement-badges {
  display: inline-flex;
  flex-wrap: wrap;
  gap: 6px;
}
</style>

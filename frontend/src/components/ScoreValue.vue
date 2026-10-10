<script setup lang="ts">
import { formatScore } from "../labels";

defineProps<{ score: number | null | undefined }>();
</script>

<template>
  <span v-if="score !== null && score !== undefined" class="score">{{ formatScore(score) }}</span>
  <span v-else class="empty-score">—</span>
</template>

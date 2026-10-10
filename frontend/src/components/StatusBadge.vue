<script setup lang="ts">
import type { StatusTone } from "../labels";

defineProps<{ label: string; tone: StatusTone }>();
</script>

<template>
  <span class="status" :class="tone">{{ label }}</span>
</template>

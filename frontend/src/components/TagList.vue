<script setup lang="ts">
defineProps<{ tags: string[] }>();
</script>

<template>
  <div class="tag-list">
    <span v-for="(tag, index) in tags" :key="tag" class="tag" :class="{ selected: index === 0 }">{{ tag }}</span>
    <span v-if="tags.length === 0" class="muted">无标签</span>
  </div>
</template>

<script setup lang="ts">
import { subjectLabel } from "../labels";

const query = defineModel<string>("query", { required: true });
const subject = defineModel<string>("subject", { required: true });
const primary = defineModel<string>("primary", { required: true });
const secondary = defineModel<string>("secondary", { required: true });
const tag = defineModel<string>("tag", { required: true });

defineProps<{
  subjectOptions: Array<{ value: string; count: number }>;
  primaryOptions: Array<{ value: string; count: number }>;
  secondaryOptions: Array<{ value: string; count: number }>;
  tagOptions: Array<{ name: string; count: number }>;
  hasActiveFilters: boolean;
}>();

const emit = defineEmits<{ reset: [] }>();
</script>

<template>
  <div class="filter-bar" aria-label="筛选评估集">
    <input v-model="query" type="search" aria-label="搜索评估集" placeholder="搜索名称、benchmark 或 Tag" />
    <button class="button" type="button" :disabled="!hasActiveFilters" @click="emit('reset')">重置筛选</button>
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
  </div>
</template>

<style scoped>
.filter-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.filter-bar input[type="search"] {
  flex: 1 1 200px;
}
.filter-bar .button {
  flex: 0 0 auto;
}
.filter-bar select {
  flex: 1 1 120px;
  min-width: 0;
}
</style>

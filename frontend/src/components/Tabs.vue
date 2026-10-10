<script setup lang="ts">
export interface TabOption {
  key: string;
  label: string;
  disabled?: boolean;
  hint?: string;
}

defineProps<{ tabs: TabOption[]; modelValue: string; label: string }>();
const emit = defineEmits<{ "update:modelValue": [value: string] }>();
</script>

<template>
  <div class="tabs" role="tablist" :aria-label="label">
    <button
      v-for="tab in tabs"
      :key="tab.key"
      class="tab"
      type="button"
      role="tab"
      :aria-selected="modelValue === tab.key"
      :disabled="tab.disabled"
      :title="tab.hint"
      @click="emit('update:modelValue', tab.key)"
    >
      {{ tab.label }}
    </button>
  </div>
</template>

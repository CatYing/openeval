<script setup lang="ts">
import { reactive } from "vue";
import type { ExtraHeader } from "../api/evaluation-types";

const props = defineProps<{ modelValue: ExtraHeader[] }>();
const emit = defineEmits<{ "update:modelValue": [value: ExtraHeader[]] }>();

const revealed = reactive<Record<number, boolean>>({});

function update(index: number, key: keyof ExtraHeader, value: string): void {
  const next = props.modelValue.map((header, position) =>
    position === index ? { ...header, [key]: value } : header,
  );
  emit("update:modelValue", next);
}

function add(): void {
  emit("update:modelValue", [...props.modelValue, { name: "", value: "" }]);
}

function remove(index: number): void {
  emit(
    "update:modelValue",
    props.modelValue.filter((_, position) => position !== index),
  );
}
</script>

<template>
  <div class="header-list">
    <div v-for="(header, index) in modelValue" :key="index" class="header-row">
      <input
        :value="header.name"
        aria-label="Header 名称"
        placeholder="X-Api-Key"
        @input="update(index, 'name', ($event.target as HTMLInputElement).value)"
      />
      <input
        :value="header.value"
        :type="revealed[index] ? 'text' : 'password'"
        aria-label="Header 值"
        placeholder="填写鉴权值"
        @input="update(index, 'value', ($event.target as HTMLInputElement).value)"
      />
      <div class="inline-actions">
        <button class="button small" type="button" @click="revealed[index] = !revealed[index]">
          {{ revealed[index] ? "隐藏" : "显示" }}
        </button>
        <button class="button small" type="button" @click="remove(index)">移除</button>
      </div>
    </div>
    <p v-if="modelValue.length === 0" class="muted">没有额外 Header。</p>
    <div class="inline-actions" style="margin-top: 10px">
      <button class="button small" type="button" @click="add">添加 Header</button>
    </div>
  </div>
</template>

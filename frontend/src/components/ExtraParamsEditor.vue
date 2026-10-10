<script setup lang="ts">
import { computed, ref, watch } from "vue";
import type { ExtraParamSpec } from "../api/management-types";

const props = defineProps<{ spec: Record<string, ExtraParamSpec>; modelValue: Record<string, unknown>; idPrefix: string }>();
const emit = defineEmits<{ "update:modelValue": [value: Record<string, unknown>]; "update:valid": [valid: boolean] }>();

// JSON 类型参数的原始文本与解析错误
const jsonText = ref<Record<string, string>>({});
const jsonErrors = ref<Record<string, string>>({});

watch(
  () => props.modelValue,
  (value) => {
    for (const key of Object.keys(props.spec)) {
      if (kindOf(key) === "json" && !(key in jsonText.value)) {
        jsonText.value[key] = key in value ? JSON.stringify(value[key], null, 2) : "";
      }
    }
  },
  { immediate: true },
);

function kindOf(key: string): "choice" | "bool" | "number" | "text" | "json" {
  const spec = props.spec[key]!;
  if (spec.choices && spec.choices.length) {
    return "choice";
  }
  const type = spec.type.replace(/\s/g, "");
  if (type.startsWith("bool")) {
    return "bool";
  }
  if (type.startsWith("int") || type.startsWith("float")) {
    return "number";
  }
  if (type.startsWith("str")) {
    return "text";
  }
  return "json";
}

function defaultText(spec: ExtraParamSpec): string {
  if (spec.value === null || spec.value === undefined) {
    return "空";
  }
  return typeof spec.value === "string" ? spec.value : JSON.stringify(spec.value);
}

function set(key: string, value: unknown, unset: boolean): void {
  const next: Record<string, unknown> = { ...props.modelValue };
  if (unset) {
    delete next[key];
  } else {
    next[key] = value;
  }
  emit("update:modelValue", next);
}

function setChoice(key: string, raw: string): void {
  if (raw === "") {
    set(key, null, true);
    return;
  }
  const choice = props.spec[key]!.choices!.find((item) => String(item) === raw);
  set(key, choice, false);
}

function setBool(key: string, raw: string): void {
  set(key, raw === "true", raw === "");
}

function setNumber(key: string, raw: string): void {
  const trimmed = raw.trim();
  set(key, Number(trimmed), trimmed === "");
}

function setText(key: string, raw: string): void {
  set(key, raw, raw === "");
}

function setJson(key: string, raw: string): void {
  jsonText.value[key] = raw;
  if (raw.trim() === "") {
    delete jsonErrors.value[key];
    emit("update:valid", Object.keys(jsonErrors.value).length === 0);
    set(key, null, true);
    return;
  }
  try {
    const parsed: unknown = JSON.parse(raw);
    delete jsonErrors.value[key];
    set(key, parsed, false);
  } catch {
    jsonErrors.value[key] = "必须是合法的 JSON";
  }
  emit("update:valid", Object.keys(jsonErrors.value).length === 0);
}

const keys = computed(() => Object.keys(props.spec));
</script>

<template>
  <div class="form-grid">
    <div v-for="key in keys" :key="key" class="field" :class="{ 'span-two': kindOf(key) === 'json' }">
      <label :for="`${idPrefix}-${key}`">{{ key }}</label>
      <select v-if="kindOf(key) === 'choice'" :id="`${idPrefix}-${key}`" :value="key in modelValue ? String(modelValue[key]) : ''" @change="setChoice(key, ($event.target as HTMLSelectElement).value)">
        <option value="">使用默认值（{{ defaultText(spec[key]!) }}）</option>
        <option v-for="choice in spec[key]!.choices" :key="String(choice)" :value="String(choice)">{{ String(choice) }}</option>
      </select>
      <select v-else-if="kindOf(key) === 'bool'" :id="`${idPrefix}-${key}`" :value="key in modelValue ? String(modelValue[key]) : ''" @change="setBool(key, ($event.target as HTMLSelectElement).value)">
        <option value="">使用默认值（{{ defaultText(spec[key]!) }}）</option>
        <option value="true">true</option>
        <option value="false">false</option>
      </select>
      <input
        v-else-if="kindOf(key) === 'number'"
        :id="`${idPrefix}-${key}`"
        type="number"
        step="any"
        :value="key in modelValue ? String(modelValue[key]) : ''"
        :placeholder="`使用默认值（${defaultText(spec[key]!)}）`"
        @input="setNumber(key, ($event.target as HTMLInputElement).value)"
      />
      <input
        v-else-if="kindOf(key) === 'text'"
        :id="`${idPrefix}-${key}`"
        :value="key in modelValue ? String(modelValue[key]) : ''"
        :placeholder="`使用默认值（${defaultText(spec[key]!)}）`"
        @input="setText(key, ($event.target as HTMLInputElement).value)"
      />
      <textarea
        v-else
        :id="`${idPrefix}-${key}`"
        rows="3"
        :value="jsonText[key] ?? ''"
        :placeholder="`JSON，留空使用默认值（${defaultText(spec[key]!)}）`"
        @input="setJson(key, ($event.target as HTMLTextAreaElement).value)"
      ></textarea>
      <span class="field-hint">{{ spec[key]!.type }} · {{ spec[key]!.description }}</span>
      <span v-if="jsonErrors[key]" class="field-hint" style="color: var(--red)">{{ jsonErrors[key] }}</span>
    </div>
  </div>
</template>

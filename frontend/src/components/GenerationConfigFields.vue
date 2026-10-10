<script setup lang="ts">
import { computed, ref, watch } from "vue";
import type { GenerationConfigInput, ReasoningEffort } from "../api/evaluation-types";

const props = defineProps<{ modelValue: GenerationConfigInput; mode: "task" | "override"; idPrefix: string }>();
const emit = defineEmits<{ "update:modelValue": [value: GenerationConfigInput]; "update:valid": [valid: boolean] }>();

const placeholder = computed(() => (props.mode === "task" ? "使用 EvalScope 默认值" : "使用公共值"));
const extraBodyText = ref(props.modelValue.extra_body ? JSON.stringify(props.modelValue.extra_body, null, 2) : "");
const extraBodyError = ref<string | null>(null);

function setNumber(key: keyof GenerationConfigInput, raw: string): void {
  const value = raw.trim() === "" ? null : Number(raw);
  emit("update:modelValue", { ...props.modelValue, [key]: value });
}

function setEffort(raw: string): void {
  emit("update:modelValue", { ...props.modelValue, reasoning_effort: (raw || null) as ReasoningEffort | null });
}

watch(extraBodyText, (text) => {
  if (!text.trim()) {
    extraBodyError.value = null;
    emit("update:modelValue", { ...props.modelValue, extra_body: null });
    emit("update:valid", true);
    return;
  }
  try {
    const parsed = JSON.parse(text) as unknown;
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      extraBodyError.value = "请填写 JSON 对象";
      emit("update:valid", false);
      return;
    }
    extraBodyError.value = null;
    emit("update:modelValue", { ...props.modelValue, extra_body: parsed as Record<string, unknown> });
    emit("update:valid", true);
  } catch {
    extraBodyError.value = "JSON 格式无效";
    emit("update:valid", false);
  }
});
</script>

<template>
  <div class="form-grid">
    <div class="field">
      <label :for="`${idPrefix}-temperature`">Temperature</label>
      <input
        :id="`${idPrefix}-temperature`"
        type="number"
        min="0"
        max="2"
        step="0.1"
        :value="modelValue.temperature ?? ''"
        :placeholder="placeholder"
        @input="setNumber('temperature', ($event.target as HTMLInputElement).value)"
      />
    </div>
    <div class="field">
      <label :for="`${idPrefix}-max-tokens`">Max tokens</label>
      <input
        :id="`${idPrefix}-max-tokens`"
        type="number"
        min="1"
        step="1"
        :value="modelValue.max_tokens ?? ''"
        :placeholder="placeholder"
        @input="setNumber('max_tokens', ($event.target as HTMLInputElement).value)"
      />
    </div>
    <div class="field">
      <label :for="`${idPrefix}-top-p`">Top p</label>
      <input
        :id="`${idPrefix}-top-p`"
        type="number"
        min="0"
        max="1"
        step="0.05"
        :value="modelValue.top_p ?? ''"
        :placeholder="placeholder"
        @input="setNumber('top_p', ($event.target as HTMLInputElement).value)"
      />
    </div>
    <div class="field">
      <label :for="`${idPrefix}-seed`">Seed</label>
      <input
        :id="`${idPrefix}-seed`"
        type="number"
        step="1"
        :value="modelValue.seed ?? ''"
        :placeholder="placeholder"
        @input="setNumber('seed', ($event.target as HTMLInputElement).value)"
      />
    </div>
    <div class="field">
      <label :for="`${idPrefix}-timeout`">请求超时（秒）</label>
      <input
        :id="`${idPrefix}-timeout`"
        type="number"
        min="1"
        step="1"
        :value="modelValue.timeout ?? ''"
        :placeholder="placeholder"
        @input="setNumber('timeout', ($event.target as HTMLInputElement).value)"
      />
    </div>
    <div class="field">
      <label :for="`${idPrefix}-reasoning`">Reasoning effort</label>
      <select :id="`${idPrefix}-reasoning`" :value="modelValue.reasoning_effort ?? ''" @change="setEffort(($event.target as HTMLSelectElement).value)">
        <option value="">{{ placeholder }}</option>
        <option value="low">low</option>
        <option value="medium">medium</option>
        <option value="high">high</option>
      </select>
    </div>
    <div class="field span-two">
      <label :for="`${idPrefix}-extra-body`">Extra body</label>
      <textarea :id="`${idPrefix}-extra-body`" v-model="extraBodyText" rows="3" placeholder="可选 JSON 对象，例如 {&quot;enable_thinking&quot;: false}"></textarea>
      <span v-if="extraBodyError" class="field-hint" style="color: var(--red)">{{ extraBodyError }}</span>
    </div>
  </div>
</template>

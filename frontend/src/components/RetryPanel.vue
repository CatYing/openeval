<script setup lang="ts">
import { ref } from "vue";
import type { ExtraHeader, RetryRequest } from "../api/evaluation-types";
import { cleanHeaders, validateHeaders } from "../headers";
import HeaderListEditor from "./HeaderListEditor.vue";

withDefaults(defineProps<{ title: string; description: string; confirmLabel?: string; busy?: boolean }>(), {
  confirmLabel: "确认重试",
});
const emit = defineEmits<{ confirm: [payload: RetryRequest]; dismiss: [] }>();

const mode = ref<"reuse" | "replace">("reuse");
const apiKey = ref("");
const headers = ref<ExtraHeader[]>([]);
const batchSize = ref<number | null>(null);
const error = ref<string | null>(null);

function submit(): void {
  const payload: RetryRequest = {};
  if (batchSize.value !== null && !Number.isNaN(batchSize.value)) {
    if (batchSize.value < 1 || batchSize.value > 64) {
      error.value = "评估并发数必须在 1 到 64 之间";
      return;
    }
    payload.eval_batch_size = batchSize.value;
  }
  if (mode.value === "replace") {
    const problem = validateHeaders(headers.value);
    if (problem) {
      error.value = problem;
      return;
    }
    payload.api_key = apiKey.value.trim() || null;
    payload.extra_headers = cleanHeaders(headers.value);
  }
  error.value = null;
  emit("confirm", payload);
}
</script>

<template>
  <section class="section card card-body" aria-live="polite">
    <div class="section-head">
      <div>
        <h2>{{ title }}</h2>
        <p>{{ description }}</p>
      </div>
    </div>
    <div class="form-grid" style="margin-top: 14px">
      <div class="field">
        <label for="retry-batch-size">评估并发数</label>
        <input id="retry-batch-size" v-model.number="batchSize" type="number" min="1" max="64" placeholder="沿用当前并发数" />
        <span class="field-hint">接口限流导致大量样本失败时，可以调小后再跑；该值会记为子任务的覆盖值。</span>
      </div>
    </div>
    <div class="choice-row" style="margin-top: 14px">
      <label class="choice"><input v-model="mode" type="radio" value="reuse" /> 复用已有凭据</label>
      <label class="choice"><input v-model="mode" type="radio" value="replace" /> 替换凭据</label>
    </div>
    <div v-if="mode === 'replace'" class="form-grid" style="margin-top: 14px">
      <div class="field span-two">
        <label for="retry-api-key">API Key</label>
        <input id="retry-api-key" v-model="apiKey" type="password" placeholder="留空则保留现有 API Key" />
      </div>
      <div class="field span-two">
        <label>额外 Header</label>
        <HeaderListEditor v-model="headers" />
        <span class="field-hint">新的凭据只写入 Kubernetes Secret，页面不会再次返回。</span>
      </div>
    </div>
    <p v-if="error" class="notice warning" role="alert" style="margin-top: 12px">{{ error }}</p>
    <div class="footer-actions">
      <button class="button" type="button" :disabled="busy" @click="emit('dismiss')">返回</button>
      <button class="button primary" type="button" :disabled="busy" @click="submit">{{ confirmLabel }}</button>
    </div>
  </section>
</template>

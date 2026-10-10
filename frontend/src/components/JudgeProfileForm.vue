<script setup lang="ts">
import { ref } from "vue";
import type { JudgeProfile, JudgeProfileInput } from "../api/management-types";
import { jsonObjectText, parseJsonObject } from "../json-object";
import { EVAL_TYPE_LABELS } from "../labels";

const props = defineProps<{ initial: JudgeProfile | null; busy?: boolean; error?: string | null }>();
const emit = defineEmits<{ submit: [payload: JudgeProfileInput]; cancel: [] }>();

const name = ref(props.initial?.name ?? "");
const modelId = ref(props.initial?.model_id ?? "");
const baseUrl = ref(props.initial?.base_url ?? "");
const apiKey = ref("");
const revealKey = ref(false);
const evalType = ref(props.initial?.eval_type ?? "openai_api");
const generationText = ref(jsonObjectText(props.initial?.generation_config));
const modelArgsText = ref(jsonObjectText(props.initial?.model_args));
const problem = ref<string | null>(null);

function submit(): void {
  if (!name.value.trim() || !modelId.value.trim() || !baseUrl.value.trim()) {
    problem.value = "名称、模型 ID 与 Base URL 都必须填写";
    return;
  }
  const generation = parseJsonObject(generationText.value);
  if (generation.error) {
    problem.value = `生成参数：${generation.error}`;
    return;
  }
  const modelArgs = parseJsonObject(modelArgsText.value);
  if (modelArgs.error) {
    problem.value = `模型参数：${modelArgs.error}`;
    return;
  }
  problem.value = null;
  emit("submit", {
    name: name.value.trim(),
    model_id: modelId.value.trim(),
    base_url: baseUrl.value.trim(),
    api_key: apiKey.value.trim() || null,
    eval_type: evalType.value,
    generation_config: generation.value!,
    model_args: modelArgs.value!,
  });
}
</script>

<template>
  <form class="card" aria-label="裁判模型表单" @submit.prevent="submit">
    <div class="form-section">
      <h2>{{ initial ? `编辑 ${initial.name}` : "新建裁判模型" }}</h2>
      <p>裁判模型通过 OpenAI 兼容接口调用，API Key 只写入 Kubernetes Secret。</p>
      <div class="form-grid">
        <div class="field">
          <label class="required" for="judge-name">名称</label>
          <input id="judge-name" v-model="name" required placeholder="例如：GPT 裁判" />
        </div>
        <div class="field">
          <label class="required" for="judge-model">模型 ID</label>
          <input id="judge-model" v-model="modelId" required placeholder="例如：qwen3-max" />
        </div>
        <div class="field span-two">
          <label class="required" for="judge-base-url">Base URL</label>
          <input id="judge-base-url" v-model="baseUrl" type="url" required placeholder="https://api.example.com/v1" />
        </div>
        <div class="field span-two">
          <label for="judge-api-key">API Key</label>
          <div class="inline-actions">
            <input
              id="judge-api-key"
              v-model="apiKey"
              :type="revealKey ? 'text' : 'password'"
              :placeholder="initial?.api_key_configured ? '留空保持现有 Key' : '可以留空'"
              style="flex: 1"
            />
            <button class="button small" type="button" @click="revealKey = !revealKey">{{ revealKey ? "隐藏" : "显示" }}</button>
          </div>
        </div>
        <div class="field">
          <label for="judge-eval-type">接口类型</label>
          <select id="judge-eval-type" v-model="evalType">
            <option v-for="(label, key) in EVAL_TYPE_LABELS" :key="key" :value="key">{{ label }}</option>
          </select>
        </div>
        <div class="field span-two">
          <label for="judge-generation">生成参数</label>
          <textarea id="judge-generation" v-model="generationText" rows="3" placeholder='JSON 对象，例如 {"temperature": 0, "max_tokens": 4096}'></textarea>
          <span class="field-hint">传给 EvalScope judge 的 generation_config，裁判请求失败的重试次数用 retries 设置。</span>
        </div>
        <div class="field span-two">
          <label for="judge-model-args">模型参数</label>
          <textarea id="judge-model-args" v-model="modelArgsText" rows="2" placeholder="JSON 对象，可以留空"></textarea>
        </div>
      </div>
      <p v-if="problem || error" class="notice warning" role="alert" style="margin-top: 14px">{{ problem ?? error }}</p>
    </div>
    <div class="footer-actions">
      <button class="button" type="button" :disabled="busy" @click="emit('cancel')">返回</button>
      <button class="button primary" type="submit" :disabled="busy">保存</button>
    </div>
  </form>
</template>

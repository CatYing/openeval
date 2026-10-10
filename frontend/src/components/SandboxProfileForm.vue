<script setup lang="ts">
import { ref } from "vue";
import type { SandboxEngine, SandboxProfile, SandboxProfileInput } from "../api/management-types";
import { jsonObjectText, parseJsonObject } from "../json-object";

const props = defineProps<{ initial: SandboxProfile | null; busy?: boolean; error?: string | null }>();
const emit = defineEmits<{ submit: [payload: SandboxProfileInput]; cancel: [] }>();

const name = ref(props.initial?.name ?? "");
const engine = ref<SandboxEngine>(props.initial?.engine ?? "docker");
const baseUrl = ref(props.initial?.base_url ?? "");
const checkUrl = ref(props.initial?.check_url ?? "");
const apiKey = ref("");
const revealKey = ref(false);
const requestTimeout = ref(props.initial?.request_timeout ?? 600);
const poolSize = ref<number | null>(props.initial?.pool_size ?? null);
const defaultConfigText = ref(jsonObjectText(props.initial?.default_config));
const problem = ref<string | null>(null);

function submit(): void {
  if (!name.value.trim() || !baseUrl.value.trim()) {
    problem.value = "名称与 Base URL 都必须填写";
    return;
  }
  const defaults = parseJsonObject(defaultConfigText.value);
  if (defaults.error) {
    problem.value = `默认配置：${defaults.error}`;
    return;
  }
  problem.value = null;
  emit("submit", {
    name: name.value.trim(),
    engine: engine.value,
    base_url: baseUrl.value.trim(),
    check_url: checkUrl.value.trim() || null,
    api_key: apiKey.value.trim() || null,
    request_timeout: requestTimeout.value,
    default_config: defaults.value!,
    pool_size: poolSize.value === null || Number.isNaN(poolSize.value) ? null : poolSize.value,
  });
}
</script>

<template>
  <form class="card" aria-label="沙箱服务表单" @submit.prevent="submit">
    <div class="form-section">
      <h2>{{ initial ? `编辑 ${initial.name}` : "新建沙箱服务" }}</h2>
      <p>沙箱服务是远程运行的 ms-enclave server，评估 Job 通过 Base URL 访问，API Key 只写入 Kubernetes Secret。</p>
      <div class="form-grid">
        <div class="field">
          <label class="required" for="sandbox-name">名称</label>
          <input id="sandbox-name" v-model="name" required placeholder="例如：集群沙箱" />
        </div>
        <div class="field">
          <label for="sandbox-engine">引擎</label>
          <select id="sandbox-engine" v-model="engine">
            <option value="docker">docker</option>
            <option value="volcengine">volcengine</option>
          </select>
        </div>
        <div class="field span-two">
          <label class="required" for="sandbox-base-url">Base URL</label>
          <input id="sandbox-base-url" v-model="baseUrl" type="url" required placeholder="http://sandbox.example.com:1234" />
          <span class="field-hint">评估 Job 内可访问的地址。</span>
        </div>
        <div class="field span-two">
          <label for="sandbox-check-url">检查地址</label>
          <input id="sandbox-check-url" v-model="checkUrl" type="url" placeholder="留空时用 Base URL" />
          <span class="field-hint">平台后端做健康检查时访问的地址，与 Job 内地址不同时填写。</span>
        </div>
        <div class="field span-two">
          <label for="sandbox-api-key">API Key</label>
          <div class="inline-actions">
            <input
              id="sandbox-api-key"
              v-model="apiKey"
              :type="revealKey ? 'text' : 'password'"
              :placeholder="initial?.api_key_configured ? '留空保持现有 Key' : '可以留空'"
              style="flex: 1"
            />
            <button class="button small" type="button" @click="revealKey = !revealKey">{{ revealKey ? "隐藏" : "显示" }}</button>
          </div>
        </div>
        <div class="field">
          <label for="sandbox-timeout">请求超时（秒）</label>
          <input id="sandbox-timeout" v-model.number="requestTimeout" type="number" min="1" max="86400" />
        </div>
        <div class="field">
          <label for="sandbox-pool">沙箱池大小</label>
          <input id="sandbox-pool" v-model.number="poolSize" type="number" min="1" max="64" placeholder="跟随评估并发数" />
        </div>
        <div class="field span-two">
          <label for="sandbox-default-config">默认配置</label>
          <textarea id="sandbox-default-config" v-model="defaultConfigText" rows="3" placeholder='JSON 对象，例如 {"memory_limit": "2g", "cpu_limit": 1}'></textarea>
          <span class="field-hint">覆盖 benchmark 登记的沙箱配置，如镜像、内存、CPU 与网络。</span>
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

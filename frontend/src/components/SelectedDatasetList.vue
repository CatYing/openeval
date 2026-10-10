<script setup lang="ts">
import type { RunOverridesInput } from "../api/evaluation-types";
import type { BenchmarkManagementItem, JudgePolicy, JudgeProfile, SandboxProfile } from "../api/management-types";
import { defaultJudgePolicy } from "../api/management-types";
import { SANDBOX_MODE_LABELS, formatNumber, metricNames } from "../labels";
import type { SelectedDataset } from "../selected-dataset";
import { showsJudgeFields, usesJudge } from "../selected-dataset";
import GenerationConfigFields from "./GenerationConfigFields.vue";
import JudgePolicyFields from "./JudgePolicyFields.vue";

const props = defineProps<{
  modelValue: SelectedDataset[];
  benchmarks: Record<string, BenchmarkManagementItem>;
  judgeProfiles: JudgeProfile[];
  sandboxProfiles: SandboxProfile[];
}>();
const emit = defineEmits<{ "update:modelValue": [value: SelectedDataset[]]; "update:valid": [valid: boolean] }>();

function patch(index: number, changes: Partial<SelectedDataset>): void {
  emit(
    "update:modelValue",
    props.modelValue.map((item, position) => (position === index ? { ...item, ...changes } : item)),
  );
}

function replace(index: number, overrides: RunOverridesInput): void {
  patch(index, { overrides });
}

function setText(index: number, key: "system_prompt" | "prompt_template", raw: string): void {
  const item = props.modelValue[index]!;
  replace(index, { ...item.overrides, [key]: raw.trim() === "" ? null : raw });
}

function setNumber(index: number, key: "eval_batch_size" | "few_shot_num", raw: string): void {
  const item = props.modelValue[index]!;
  replace(index, { ...item.overrides, [key]: raw.trim() === "" ? null : Number(raw) });
}

function setJudgePolicy(index: number, policy: JudgePolicy): void {
  patch(index, { judge_policy: policy });
}

function remove(index: number): void {
  emit(
    "update:modelValue",
    props.modelValue.filter((_, position) => position !== index),
  );
}

function benchmarkOf(item: SelectedDataset): BenchmarkManagementItem | undefined {
  return props.benchmarks[item.dataset.benchmark_name];
}

function judgeName(id: string | null): string {
  return props.judgeProfiles.find((profile) => profile.id === id)?.name ?? "未选择";
}

function sandboxName(id: string | null): string {
  return props.sandboxProfiles.find((profile) => profile.id === id)?.name ?? "未设置";
}
</script>

<template>
  <div>
    <p v-if="modelValue.length === 0" class="muted">还没有选择评估集。</p>
    <div v-for="(item, index) in modelValue" :key="item.dataset.id" class="selected-group" data-selected-item>
      <div class="selected-row">
        <div>
          <strong>{{ item.dataset.pretty_name }}</strong>
          <span class="table-subtitle">
            {{ item.dataset.benchmark_name }} · {{ formatNumber(item.dataset.sample_count) }} 样本 · split
            {{ item.dataset.eval_split ?? "—" }}
          </span>
        </div>
        <span class="status success">{{ item.dataset.primary_metric ?? metricNames(item.dataset.metric_list)[0] ?? "得分" }}</span>
        <span class="muted">
          <template v-if="usesJudge(benchmarkOf(item), item.judge_policy)">裁判 {{ judgeName(item.judge_profile_id) }}</template>
          <template v-if="benchmarkOf(item)?.requirements.sandbox_mode !== 'none' && benchmarkOf(item)">
            <template v-if="usesJudge(benchmarkOf(item), item.judge_policy)"> · </template>沙箱 {{ sandboxName(item.sandbox_profile_id) }}
          </template>
        </span>
        <button class="button small" type="button" @click="remove(index)">移除</button>
      </div>
      <details v-if="showsJudgeFields(benchmarkOf(item)) || benchmarkOf(item)?.requirements.sandbox_mode !== 'none'" class="panel" open>
        <summary>{{ item.dataset.pretty_name }} 裁判与沙箱</summary>
        <div class="panel-content">
          <template v-if="showsJudgeFields(benchmarkOf(item))">
            <div class="form-grid">
              <div class="field span-two">
                <label :for="`judge-${index}-profile`">裁判模型</label>
                <select :id="`judge-${index}-profile`" :value="item.judge_profile_id ?? ''" @change="patch(index, { judge_profile_id: ($event.target as HTMLSelectElement).value || null })">
                  <option value="">未选择</option>
                  <option v-for="profile in judgeProfiles" :key="profile.id" :value="profile.id">{{ profile.name }} · {{ profile.model_id }}</option>
                </select>
                <span class="field-hint">
                  {{ benchmarkOf(item)!.requirements.judge_required ? "该评估集必须使用裁判模型判分。" : benchmarkOf(item)!.requirements.judge_by_default ? "该评估集默认使用裁判模型判分。" : "该评估集默认规则判分，选择裁判模型判分时需要裁判模型。" }}
                </span>
              </div>
            </div>
            <div style="margin-top: 14px">
              <JudgePolicyFields
                :model-value="item.judge_policy ?? defaultJudgePolicy()"
                :id-prefix="`judge-${index}`"
                :judge-required="benchmarkOf(item)!.requirements.judge_required"
                :supports-position-swap="benchmarkOf(item)!.requirements.supports_position_swap"
                @update:model-value="(policy) => setJudgePolicy(index, policy)"
              />
            </div>
          </template>
          <div v-if="benchmarkOf(item)?.requirements.sandbox_mode !== 'none'" class="form-grid" :style="showsJudgeFields(benchmarkOf(item)) ? 'margin-top: 14px' : ''">
            <div class="field span-two">
              <label :for="`sandbox-${index}-profile`">沙箱服务</label>
              <select :id="`sandbox-${index}-profile`" :value="item.sandbox_profile_id ?? ''" @change="patch(index, { sandbox_profile_id: ($event.target as HTMLSelectElement).value || null })">
                <option value="">{{ benchmarkOf(item)!.requirements.sandbox_mode === "required" ? "未设置" : "不使用沙箱，在 Job 内直接执行" }}</option>
                <option v-for="profile in sandboxProfiles" :key="profile.id" :value="profile.id">{{ profile.name }} · {{ profile.base_url }}</option>
              </select>
              <span class="field-hint">{{ SANDBOX_MODE_LABELS[benchmarkOf(item)!.requirements.sandbox_mode].label }}；一个任务里只能有一个使用沙箱的评估集。</span>
            </div>
          </div>
        </div>
      </details>
      <details class="panel">
        <summary>{{ item.dataset.pretty_name }} 专属覆盖值</summary>
        <div class="panel-content">
          <GenerationConfigFields
            :model-value="item.overrides.generation ?? { temperature: null, max_tokens: null, top_p: null, seed: null, timeout: null, reasoning_effort: null, extra_body: null }"
            mode="override"
            :id-prefix="`override-${index}`"
            @update:model-value="(value) => replace(index, { ...item.overrides, generation: value })"
            @update:valid="(valid) => emit('update:valid', valid)"
          />
          <div class="form-grid" style="margin-top: 14px">
            <div class="field">
              <label :for="`override-${index}-batch`">评估并发数</label>
              <input
                :id="`override-${index}-batch`"
                type="number"
                min="1"
                max="64"
                :value="item.overrides.eval_batch_size ?? ''"
                placeholder="使用公共值"
                @input="setNumber(index, 'eval_batch_size', ($event.target as HTMLInputElement).value)"
              />
            </div>
            <div class="field">
              <label :for="`override-${index}-fewshot`">Few-shot 数量</label>
              <input
                :id="`override-${index}-fewshot`"
                type="number"
                min="0"
                :value="item.overrides.few_shot_num ?? ''"
                placeholder="使用 benchmark 默认值"
                @input="setNumber(index, 'few_shot_num', ($event.target as HTMLInputElement).value)"
              />
            </div>
            <div class="field span-two">
              <label :for="`override-${index}-system`">System prompt</label>
              <textarea
                :id="`override-${index}-system`"
                rows="2"
                :value="item.overrides.system_prompt ?? ''"
                placeholder="使用 benchmark 默认值"
                @input="setText(index, 'system_prompt', ($event.target as HTMLTextAreaElement).value)"
              ></textarea>
            </div>
            <div class="field span-two">
              <label :for="`override-${index}-prompt`">Prompt 模板</label>
              <textarea
                :id="`override-${index}-prompt`"
                rows="3"
                :value="item.overrides.prompt_template ?? ''"
                placeholder="使用 benchmark 默认值，占位符与 EvalScope adapter 一致"
                @input="setText(index, 'prompt_template', ($event.target as HTMLTextAreaElement).value)"
              ></textarea>
            </div>
          </div>
        </div>
      </details>
    </div>
  </div>
</template>

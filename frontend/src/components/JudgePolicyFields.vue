<script setup lang="ts">
import type { JudgeAggregation, JudgePolicy, JudgeStrategy, PositionSwap } from "../api/management-types";
import { JUDGE_AGGREGATION_LABELS, JUDGE_STRATEGY_LABELS, POSITION_SWAP_LABELS } from "../labels";

const props = defineProps<{ modelValue: JudgePolicy; idPrefix: string; judgeRequired: boolean; supportsPositionSwap: boolean }>();
const emit = defineEmits<{ "update:modelValue": [value: JudgePolicy] }>();

function set<K extends keyof JudgePolicy>(key: K, value: JudgePolicy[K]): void {
  emit("update:modelValue", { ...props.modelValue, [key]: value });
}

// 必须裁判的评估集不能选规则判分或规则优先
function strategyDisabled(strategy: string): boolean {
  return props.judgeRequired && (strategy === "rule" || strategy === "llm_recall");
}
</script>

<template>
  <div class="form-grid">
    <div class="field">
      <label :for="`${idPrefix}-strategy`">判分策略</label>
      <select :id="`${idPrefix}-strategy`" :value="modelValue.strategy" @change="set('strategy', ($event.target as HTMLSelectElement).value as JudgeStrategy)">
        <option v-for="(label, key) in JUDGE_STRATEGY_LABELS" :key="key" :value="key" :disabled="strategyDisabled(key)">{{ label }}</option>
      </select>
    </div>
    <div class="field">
      <label :for="`${idPrefix}-repeats`">裁判次数</label>
      <input :id="`${idPrefix}-repeats`" type="number" min="1" max="10" :value="modelValue.repeats" @input="set('repeats', Number(($event.target as HTMLInputElement).value) || 1)" />
    </div>
    <div class="field">
      <label :for="`${idPrefix}-aggregation`">多次裁判聚合</label>
      <select :id="`${idPrefix}-aggregation`" :value="modelValue.aggregation" @change="set('aggregation', ($event.target as HTMLSelectElement).value as JudgeAggregation)">
        <option v-for="(label, key) in JUDGE_AGGREGATION_LABELS" :key="key" :value="key">{{ label }}</option>
      </select>
    </div>
    <div class="field">
      <label :for="`${idPrefix}-swap`">位置交换</label>
      <select :id="`${idPrefix}-swap`" :value="modelValue.position_swap" @change="set('position_swap', ($event.target as HTMLSelectElement).value as PositionSwap)">
        <option v-for="(label, key) in POSITION_SWAP_LABELS" :key="key" :value="key" :disabled="key === 'on' && !supportsPositionSwap">{{ label }}</option>
      </select>
      <span v-if="!supportsPositionSwap" class="field-hint">该评估集不支持位置交换。</span>
    </div>
  </div>
</template>

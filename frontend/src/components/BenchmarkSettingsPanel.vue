<script setup lang="ts">
import { computed, ref, watch } from "vue";
import type {
  BenchmarkManagementDetail,
  BenchmarkSettingsInput,
  JudgePolicy,
  JudgeProfile,
  SandboxProfile,
} from "../api/management-types";
import { defaultJudgePolicy } from "../api/management-types";
import { DATASET_STATUS_LABELS, SANDBOX_MODE_LABELS, SCORING_LABELS, formatNumber } from "../labels";
import ExtraParamsEditor from "./ExtraParamsEditor.vue";
import JudgePolicyFields from "./JudgePolicyFields.vue";
import RequirementBadges from "./RequirementBadges.vue";

const props = defineProps<{
  detail: BenchmarkManagementDetail;
  judgeProfiles: JudgeProfile[];
  sandboxProfiles: SandboxProfile[];
  busy?: boolean;
  error?: string | null;
}>();
const emit = defineEmits<{ save: [payload: BenchmarkSettingsInput] }>();

const enabled = ref(false);
const judgeProfileId = ref("");
const judgePolicy = ref<JudgePolicy>(defaultJudgePolicy());
const sandboxProfileId = ref("");
const extraParams = ref<Record<string, unknown>>({});
const extraParamsValid = ref(true);
const subsets = ref<string[]>([]);
const notes = ref("");
const problem = ref<string | null>(null);

function toggleSubset(name: string, on: boolean): void {
  const next = subsets.value.filter((item) => item !== name);
  if (on) {
    next.push(name);
  }
  // 按目录顺序保存，方便与后端返回值比较
  subsets.value = props.detail.subset_list.filter((item) => next.includes(item));
}

watch(
  () => props.detail,
  (detail) => {
    enabled.value = detail.settings.enabled;
    judgeProfileId.value = detail.settings.judge_profile?.id ?? "";
    judgePolicy.value = detail.settings.judge_policy ?? defaultJudgePolicy();
    sandboxProfileId.value = detail.settings.sandbox_profile?.id ?? "";
    extraParams.value = { ...detail.settings.extra_params };
    subsets.value = [...detail.effective_subsets];
    notes.value = detail.settings.notes;
    problem.value = null;
  },
  { immediate: true },
);

const requirements = computed(() => props.detail.requirements);
const showJudge = computed(
  () => requirements.value.judge_required || requirements.value.judge_by_default || requirements.value.has_judge_definition,
);
const showSandbox = computed(() => requirements.value.sandbox_mode !== "none");
const hasExtraParams = computed(() => Object.keys(props.detail.extra_params_spec).length > 0);

// 允许评估时需要的裁判与沙箱配置在提交前检查，与后端规则一致
function judgeNeeded(): boolean {
  const strategy = judgePolicy.value.strategy;
  return (
    requirements.value.judge_required ||
    (requirements.value.judge_by_default && strategy !== "rule") ||
    strategy === "llm" ||
    strategy === "llm_recall"
  );
}

function submit(): void {
  if (enabled.value && !requirements.value.snapshot_compatible) {
    problem.value = `该评估集不能允许评估：${requirements.value.limitation}`;
    return;
  }
  if (enabled.value && judgeNeeded() && !judgeProfileId.value) {
    problem.value = "该评估集需要裁判模型，请先选择默认裁判模型";
    return;
  }
  if (enabled.value && requirements.value.sandbox_mode === "required" && !sandboxProfileId.value) {
    problem.value = "该评估集需要沙箱服务，请先选择默认沙箱服务";
    return;
  }
  if (!extraParamsValid.value) {
    problem.value = "额外参数里有不合法的 JSON";
    return;
  }
  if (props.detail.subset_list.length > 1 && subsets.value.length === 0) {
    problem.value = "至少要选择一个 subset";
    return;
  }
  problem.value = null;
  const payload: BenchmarkSettingsInput = {
    enabled: enabled.value,
    extra_params: extraParams.value,
    notes: notes.value,
  };
  if (props.detail.subset_list.length > 1) {
    // 与默认值相同时清空设置，跟随目录默认
    const defaults = props.detail.default_subsets.length ? props.detail.default_subsets : props.detail.subset_list;
    const sameAsDefault = subsets.value.length === defaults.length && subsets.value.every((name, index) => name === defaults[index]);
    if (sameAsDefault) {
      payload.clear_subset_list = true;
    } else {
      payload.subset_list = subsets.value;
    }
  }
  if (showJudge.value) {
    payload.judge_policy = judgePolicy.value;
    if (judgeProfileId.value) {
      payload.judge_profile_id = judgeProfileId.value;
    } else {
      payload.clear_judge_profile = true;
    }
  }
  if (showSandbox.value) {
    if (sandboxProfileId.value) {
      payload.sandbox_profile_id = sandboxProfileId.value;
    } else {
      payload.clear_sandbox_profile = true;
    }
  }
  emit("save", payload);
}
</script>

<template>
  <form class="card" aria-label="评估集配置" @submit.prevent="submit">
    <div class="form-section">
      <div class="section-head" style="margin-bottom: 12px">
        <div>
          <h2 style="margin: 0 0 4px">{{ detail.pretty_name }}</h2>
          <p style="margin: 0" class="muted">{{ detail.name }} · EvalScope {{ detail.evaluation_version }}</p>
        </div>
        <RequirementBadges
          :scoring-policy="requirements.scoring_policy"
          :sandbox-mode="requirements.sandbox_mode"
          :pip-requirements="requirements.pip_requirements"
          :snapshot-compatible="requirements.snapshot_compatible"
        />
      </div>
      <dl class="key-value">
        <div><dt>来源</dt><dd>{{ detail.dataset_id }}</dd></div>
        <div><dt>样本数</dt><dd>{{ formatNumber(detail.sample_count) }}</dd></div>
        <div><dt>Eval split</dt><dd>{{ detail.eval_split ?? "—" }}</dd></div>
        <div><dt>Subset</dt><dd>{{ detail.subset_count }} 个（默认 {{ detail.default_subset }}）</dd></div>
        <div><dt>Few-shot</dt><dd>{{ detail.few_shot_num }}</dd></div>
        <div><dt>指标</dt><dd>{{ detail.metric_names.join(", ") }}</dd></div>
        <div><dt>判分</dt><dd>{{ SCORING_LABELS[requirements.scoring_policy].label }}</dd></div>
        <div><dt>沙箱</dt><dd>{{ SANDBOX_MODE_LABELS[requirements.sandbox_mode].label }}<template v-if="requirements.sandbox_image"> · {{ requirements.sandbox_image }}</template></dd></div>
        <div><dt>额外 pip 依赖</dt><dd>{{ requirements.pip_requirements.length ? requirements.pip_requirements.join(", ") : "无" }}</dd></div>
        <div><dt>NLTK 数据</dt><dd>{{ requirements.nltk_resources.length ? requirements.nltk_resources.join(", ") : "无" }}</dd></div>
        <div><dt>引入状态</dt><dd>{{ detail.dataset ? DATASET_STATUS_LABELS[detail.dataset.status].label : "未引入" }}</dd></div>
        <div><dt>标签</dt><dd>{{ detail.tags.join(", ") || "无" }}</dd></div>
      </dl>
      <p v-if="requirements.limitation" class="notice warning" style="margin-top: 14px">{{ requirements.limitation }}</p>
      <p v-else-if="!detail.settings.enabled && detail.enable_blockers.length" class="notice" style="margin-top: 14px">
        允许评估前需要：{{ detail.enable_blockers.join("；") }}
      </p>
    </div>

    <div class="form-section">
      <h2>发起评估</h2>
      <p>控制该评估集能否用于发起模型评估。关闭后仍可引入和查看，只是不能发起新的评估，已有结果不受影响。</p>
      <label class="choice">
        <input v-model="enabled" type="checkbox" :disabled="!requirements.snapshot_compatible" />
        <span>允许用于发起模型评估</span>
      </label>
    </div>

    <div v-if="showJudge" class="form-section">
      <h2>默认裁判模型</h2>
      <p>发起评估时默认使用这里的裁判模型与策略，可以在发起评估时改选。</p>
      <div class="form-grid">
        <div class="field span-two">
          <label for="setting-judge-profile">裁判模型</label>
          <select id="setting-judge-profile" v-model="judgeProfileId">
            <option value="">未设置</option>
            <option v-for="profile in judgeProfiles" :key="profile.id" :value="profile.id">{{ profile.name }} · {{ profile.model_id }}</option>
          </select>
          <span v-if="judgeProfiles.length === 0" class="field-hint">还没有裁判模型，请先在「裁判模型」Tab 创建。</span>
        </div>
      </div>
      <div style="margin-top: 14px">
        <JudgePolicyFields v-model="judgePolicy" id-prefix="setting-policy" :judge-required="requirements.judge_required" :supports-position-swap="requirements.supports_position_swap" />
      </div>
    </div>

    <div v-if="showSandbox" class="form-section">
      <h2>默认沙箱服务</h2>
      <p>{{ requirements.sandbox_mode === "required" ? "该评估集必须在沙箱中执行代码。" : "不设置时在评估 Job 内直接执行代码。" }}</p>
      <div class="form-grid">
        <div class="field span-two">
          <label for="setting-sandbox-profile">沙箱服务</label>
          <select id="setting-sandbox-profile" v-model="sandboxProfileId">
            <option value="">未设置</option>
            <option v-for="profile in sandboxProfiles" :key="profile.id" :value="profile.id">{{ profile.name }} · {{ profile.base_url }}</option>
          </select>
          <span v-if="sandboxProfiles.length === 0" class="field-hint">还没有沙箱服务，请先在「沙箱服务」Tab 创建。</span>
        </div>
      </div>
    </div>

    <div v-if="detail.subset_list.length > 1" class="form-section">
      <h2>参与的 subset</h2>
      <p>
        引入与评估只使用勾选的 subset，保存后需要重新引入才会生效。
        <template v-if="detail.default_subsets.length">默认只取 {{ detail.default_subsets.join("、") }}，其余 subset 与之重叠。</template>
        <template v-else>默认使用全部 {{ detail.subset_list.length }} 个 subset。</template>
      </p>
      <div class="inline-actions" style="margin-bottom: 10px">
        <button class="button small" type="button" @click="subsets = [...detail.subset_list]">全选</button>
        <button class="button small" type="button" @click="subsets = detail.default_subsets.length ? [...detail.default_subsets] : [...detail.subset_list]">恢复默认</button>
        <span class="muted">已选 {{ subsets.length }} / {{ detail.subset_list.length }}</span>
      </div>
      <div class="subset-grid">
        <label v-for="name in detail.subset_list" :key="name" class="choice">
          <input type="checkbox" :value="name" :checked="subsets.includes(name)" @change="toggleSubset(name, ($event.target as HTMLInputElement).checked)" />
          <span>{{ name }}</span>
        </label>
      </div>
    </div>

    <div v-if="hasExtraParams" class="form-section">
      <h2>额外参数</h2>
      <p>EvalScope 为该评估集声明的 extra_params，留空使用默认值。</p>
      <ExtraParamsEditor v-model="extraParams" :spec="detail.extra_params_spec" id-prefix="setting-extra" @update:valid="(valid) => (extraParamsValid = valid)" />
    </div>

    <div class="form-section">
      <h2>备注</h2>
      <p>只在管理页面显示。</p>
      <textarea v-model="notes" rows="2" aria-label="备注"></textarea>
      <p v-if="problem || error" class="notice warning" role="alert" style="margin-top: 14px">{{ problem ?? error }}</p>
    </div>
    <div class="footer-actions">
      <button class="button primary" type="submit" :disabled="busy">保存配置</button>
    </div>
  </form>
</template>

<style scoped>
.subset-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
  gap: 8px 16px;
  max-height: 260px;
  overflow-y: auto;
}
</style>

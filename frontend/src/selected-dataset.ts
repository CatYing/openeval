import type { RunOverridesInput } from "./api/evaluation-types";
import type { BenchmarkManagementItem, JudgePolicy } from "./api/management-types";
import type { DatasetSummary } from "./api/types";

export interface SelectedDataset {
  dataset: DatasetSummary;
  overrides: RunOverridesInput;
  judge_profile_id: string | null;
  judge_policy: JudgePolicy | null;
  sandbox_profile_id: string | null;
}

// 评估集是否会用到裁判模型：必须裁判、默认裁判且策略不是规则、或策略明确选了裁判
export function usesJudge(benchmark: BenchmarkManagementItem | undefined, policy: JudgePolicy | null): boolean {
  if (!benchmark) {
    return false;
  }
  const strategy = policy?.strategy ?? "auto";
  if (benchmark.requirements.judge_required) {
    return true;
  }
  if (benchmark.requirements.judge_by_default && strategy !== "rule") {
    return true;
  }
  return strategy === "llm" || strategy === "llm_recall";
}

export function showsJudgeFields(benchmark: BenchmarkManagementItem | undefined): boolean {
  if (!benchmark) {
    return false;
  }
  const { judge_required, judge_by_default, has_judge_definition } = benchmark.requirements;
  return judge_required || judge_by_default || has_judge_definition;
}

// 提交前检查：返回第一条缺失配置的提示，没有问题时返回 null
export function missingRequirement(item: SelectedDataset, benchmark: BenchmarkManagementItem | undefined): string | null {
  if (!benchmark) {
    return null;
  }
  if (usesJudge(benchmark, item.judge_policy) && !item.judge_profile_id) {
    return `评估集 ${item.dataset.pretty_name} 需要裁判模型，请选择裁判模型或在评估集管理中设置默认值。`;
  }
  if (benchmark.requirements.sandbox_mode === "required" && !item.sandbox_profile_id) {
    return `评估集 ${item.dataset.pretty_name} 需要沙箱服务，请在评估集管理中设置默认沙箱服务。`;
  }
  return null;
}

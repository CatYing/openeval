import type { DatasetStatus } from "./types";

export type JudgeStrategy = "auto" | "rule" | "llm" | "llm_recall";
export type JudgeAggregation = "mean" | "median" | "majority_vote";
export type PositionSwap = "auto" | "on" | "off";
export type SandboxEngine = "docker" | "volcengine";
export type ScoringPolicy = "rule_default" | "judge_default" | "judge_only";
export type SandboxMode = "none" | "optional" | "required";

export interface JudgePolicy {
  strategy: JudgeStrategy;
  repeats: number;
  position_swap: PositionSwap;
  aggregation: JudgeAggregation;
  min_valid_judges: number;
}

export interface ProfileRef {
  id: string;
  name: string;
}

export interface JudgeProfile {
  id: string;
  name: string;
  model_id: string;
  base_url: string;
  eval_type: string;
  api_key_configured: boolean;
  generation_config: Record<string, unknown>;
  model_args: Record<string, unknown>;
  last_test_at: string | null;
  last_test_ok: boolean | null;
  last_test_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface JudgeProfileInput {
  name: string;
  model_id: string;
  base_url: string;
  api_key: string | null;
  eval_type: string;
  generation_config: Record<string, unknown>;
  model_args: Record<string, unknown>;
}

export interface SandboxProfile {
  id: string;
  name: string;
  engine: SandboxEngine;
  base_url: string;
  check_url: string | null;
  api_key_configured: boolean;
  request_timeout: number;
  default_config: Record<string, unknown>;
  pool_size: number | null;
  last_check_at: string | null;
  last_check_ok: boolean | null;
  last_check_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface SandboxProfileInput {
  name: string;
  engine: SandboxEngine;
  base_url: string;
  check_url: string | null;
  api_key: string | null;
  request_timeout: number;
  default_config: Record<string, unknown>;
  pool_size: number | null;
}

export interface CheckResult {
  ok: boolean;
  latency_ms: number;
  message: string;
}

export interface ExtraParamSpec {
  type: string;
  description: string;
  value: unknown;
  choices?: unknown[];
}

export interface BenchmarkRequirements {
  scoring_policy: ScoringPolicy;
  judge_required: boolean;
  judge_by_default: boolean;
  has_judge_definition: boolean;
  supports_position_swap: boolean;
  sandbox_mode: SandboxMode;
  sandbox_image: string | null;
  review_timeout: number | null;
  pip_requirements: string[];
  import_modules: string[];
  nltk_resources: string[];
  custom_loader: string[];
  split_as_subset: boolean;
  reformat_subset: boolean;
  snapshot_compatible: boolean;
  limitation: string | null;
}

export interface BenchmarkSettingsView {
  enabled: boolean;
  judge_profile: ProfileRef | null;
  judge_policy: JudgePolicy | null;
  sandbox_profile: ProfileRef | null;
  extra_params: Record<string, unknown>;
  subset_list: string[] | null;
  notes: string;
  updated_at: string | null;
}

export interface BenchmarkManagementItem {
  name: string;
  pretty_name: string;
  tags: string[];
  dataset_id: string;
  subset_count: number;
  eval_split: string | null;
  train_split: string | null;
  few_shot_num: number;
  metric_names: string[];
  primary_metric: string | null;
  sample_count: number | null;
  requirements: BenchmarkRequirements;
  settings: BenchmarkSettingsView;
  dataset: { id: string; status: DatasetStatus; sample_count: number | null } | null;
  can_enable: boolean;
  enable_blockers: string[];
}

export interface BenchmarkManagementDetail extends BenchmarkManagementItem {
  description: string;
  subset_list: string[];
  default_subsets: string[];
  effective_subsets: string[];
  default_subset: string;
  prompt_template: string | null;
  system_prompt: string | null;
  metric_list: unknown[];
  aggregation: string;
  evaluation_version: string;
  extra_params_spec: Record<string, ExtraParamSpec>;
  sandbox_config: Record<string, unknown>;
  readme_zh: string;
  sample_example: Record<string, unknown> | null;
}

export interface BenchmarkSettingsInput {
  enabled?: boolean;
  judge_profile_id?: string | null;
  clear_judge_profile?: boolean;
  judge_policy?: JudgePolicy | null;
  sandbox_profile_id?: string | null;
  clear_sandbox_profile?: boolean;
  extra_params?: Record<string, unknown>;
  subset_list?: string[] | null;
  clear_subset_list?: boolean;
  notes?: string;
}

export function defaultJudgePolicy(): JudgePolicy {
  return { strategy: "auto", repeats: 1, position_swap: "auto", aggregation: "mean", min_valid_judges: 1 };
}

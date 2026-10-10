import type { JudgePolicy, ProfileRef } from "./management-types";

export type TaskStatus = "queued" | "running" | "succeeded" | "partial" | "failed" | "cancelled";
export type RunStatus = "queued" | "running" | "succeeded" | "failed" | "cancelled";
export type EvaluationStage = "preparing" | "evaluating" | "uploading" | "publishing";
export type SampleResultKind = "passed" | "partial" | "failed";
export type ReasoningEffort = "low" | "medium" | "high";

export interface ExtraHeader {
  name: string;
  value: string;
}

export interface GenerationConfigInput {
  temperature: number | null;
  max_tokens: number | null;
  top_p: number | null;
  seed: number | null;
  timeout: number | null;
  reasoning_effort: ReasoningEffort | null;
  extra_body: Record<string, unknown> | null;
}

export interface RunOverridesInput {
  generation: GenerationConfigInput | null;
  eval_batch_size: number | null;
  few_shot_num: number | null;
  system_prompt: string | null;
  prompt_template: string | null;
}

export interface DatasetSelectionInput {
  dataset_id: string;
  overrides: RunOverridesInput | null;
  judge_profile_id?: string | null;
  judge_policy?: JudgePolicy | null;
  sandbox_profile_id?: string | null;
}

export interface EvaluationTaskCreateRequest {
  name: string;
  model_id: string;
  base_url: string;
  api_key: string | null;
  extra_headers: ExtraHeader[];
  generation_config: GenerationConfigInput;
  eval_batch_size: number;
  datasets: DatasetSelectionInput[];
}

export interface ConnectionTestRequest {
  model_id: string;
  base_url: string;
  api_key: string | null;
  extra_headers: ExtraHeader[];
}

export interface ConnectionTestResponse {
  ok: boolean;
  latency_ms: number;
  reply_preview: string | null;
  error: string | null;
}

export interface RetryRequest {
  api_key?: string | null;
  extra_headers?: ExtraHeader[] | null;
  eval_batch_size?: number | null;
}

export interface AttemptProgress {
  processed: number;
  total: number | null;
}

export interface AttemptError {
  code: string;
  message: string;
}

export interface EvaluationAttemptItem {
  id: string;
  attempt_number: number;
  status: RunStatus;
  stage: EvaluationStage | null;
  progress: AttemptProgress | null;
  job_name: string | null;
  error: AttemptError | null;
  resume_from_attempt_id: string | null;
  artifacts_uploaded: boolean;
  created_at: string;
  dispatched_at: string | null;
  started_at: string | null;
  completed_at: string | null;
}

export interface RunDatasetRef {
  id: string;
  benchmark_name: string;
  pretty_name: string;
}

export interface EvaluationRunSummary {
  id: string;
  dataset: RunDatasetRef;
  status: RunStatus;
  score: number | null;
}

export interface EvaluationRunItem {
  id: string;
  task_id: string;
  dataset: RunDatasetRef;
  status: RunStatus;
  attempt_count: number;
  current_attempt: EvaluationAttemptItem | null;
  attempts: EvaluationAttemptItem[];
  overrides: Record<string, unknown>;
  judge_profile: ProfileRef | null;
  judge_policy: JudgePolicy | null;
  sandbox_profile: ProfileRef | null;
  extra_params: Record<string, unknown>;
  sample_total: number;
  sample_processed: number;
  sample_errored: number;
  score: number | null;
  primary_metric: string | null;
  metrics: Record<string, number> | null;
  execution_summary: { requested: number; succeeded: number; errored: number; incomplete: boolean } | null;
  perf_summary: Record<string, unknown> | null;
  artifact_kinds: string[];
  evalscope_version: string | null;
  duration_seconds: number | null;
  can_cancel: boolean;
  can_retry: boolean;
  can_resume: boolean;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface EvaluationTaskItem {
  id: string;
  name: string;
  model_id: string;
  status: TaskStatus;
  average_score: number | null;
  run_count: number;
  succeeded_run_count: number;
  sample_total: number;
  sample_processed: number;
  sample_errored: number;
  runs: EvaluationRunSummary[];
  can_cancel: boolean;
  can_retry: boolean;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface EvaluationTaskDetail extends EvaluationTaskItem {
  base_url: string;
  api_key_configured: boolean;
  extra_header_names: string[];
  generation_config: Record<string, unknown>;
  eval_batch_size: number;
  runner_image: string;
  kubernetes_namespace: string;
  run_details: EvaluationRunItem[];
}

export interface EvaluationTasksSummary {
  running: number;
  queued: number;
  succeeded_today: number;
  partial_today: number;
}

export interface AttemptLogItem {
  sequence: number;
  occurred_at: string;
  level: "debug" | "info" | "warning" | "error";
  source: "runner" | "evalscope";
  stage: string | null;
  message: string;
}

export interface SampleResultItem {
  subset: string;
  sample_index: number;
  input_text: string;
  target: string | null;
  prediction: string | null;
  extracted_prediction: string | null;
  score: number | null;
  metric_values: Record<string, number>;
  status: string;
  result: SampleResultKind;
  input_tokens: number | null;
  output_tokens: number | null;
  latency_seconds: number | null;
}

export interface SampleResultPage {
  items: SampleResultItem[];
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
  counts: { passed: number; partial: number; failed: number };
}

export type RunArtifactKind = "report" | "predictions" | "reviews" | "log" | "config";

export function emptyGenerationConfig(): GenerationConfigInput {
  return {
    temperature: null,
    max_tokens: null,
    top_p: null,
    seed: null,
    timeout: null,
    reasoning_effort: null,
    extra_body: null,
  };
}

export function emptyOverrides(): RunOverridesInput {
  return {
    generation: emptyGenerationConfig(),
    eval_batch_size: null,
    few_shot_num: null,
    system_prompt: null,
    prompt_template: null,
  };
}

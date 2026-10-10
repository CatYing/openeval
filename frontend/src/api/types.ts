import type { SandboxMode, ScoringPolicy } from "./management-types";

export type DatasetStatus = "importing" | "ready" | "failed";
export type ImportStatus = "queued" | "running" | "succeeded" | "failed" | "cancelled";
export type ImportStage = "resolving_source" | "downloading" | "validating" | "uploading" | "publishing";

export interface ApiErrorBody {
  error: { code: string; message: string; details: Record<string, unknown> };
}

export interface DatasetRef {
  id: string;
  status: DatasetStatus;
}

export interface BenchmarkCatalogItem {
  benchmark_name: string;
  pretty_name: string;
  category: string;
  tags: string[];
  dataset_id: string;
  eval_split: string | null;
  metric_list: unknown[];
  primary_metric: string | null;
  sample_count: number | null;
  enabled: boolean;
  dataset: DatasetRef | null;
  scoring_policy: ScoringPolicy;
  sandbox_mode: SandboxMode;
  snapshot_compatible: boolean;
  pip_requirements: string[];
  disabled_reason: string | null;
}

export interface BenchmarkCatalogDetail extends BenchmarkCatalogItem {
  train_split: string | null;
  subset_list: string[];
  import_subsets: string[];
  few_shot_num: number;
  prompt_template: string | null;
  description: string;
  readme_zh: string;
  readme_en: string;
  sample_example: Record<string, unknown> | null;
}

export interface ImportProgress {
  processed: number;
  total: number | null;
  unit: string | null;
}

export interface ImportErrorInfo {
  code: string;
  message: string;
}

export interface DatasetImportRef {
  id: string;
  status: ImportStatus;
  stage: ImportStage | null;
  progress: ImportProgress | null;
  error: ImportErrorInfo | null;
}

export interface DatasetSummary {
  id: string;
  benchmark_name: string;
  pretty_name: string;
  description: string;
  tags: string[];
  source_dataset_id: string;
  dataset_hub: string;
  eval_split: string | null;
  metric_list: unknown[];
  primary_metric: string | null;
  category: string | null;
  status: DatasetStatus;
  sample_count: number | null;
  total_size_bytes: number | null;
  imported_at: string | null;
  latest_import: DatasetImportRef | null;
  evaluation_enabled: boolean;
  created_at: string;
  updated_at: string;
}

export interface SplitCount {
  split: string;
  sample_count: number;
}

export interface ColumnInfo {
  name: string;
  data_type: string;
}

export interface DatasetDetail extends DatasetSummary {
  train_split: string | null;
  subset_list: string[];
  few_shot_num: number;
  prompt_template: string | null;
  split_counts: SplitCount[];
  columns: ColumnInfo[];
  sample_preview: Record<string, unknown>[];
  content_sha256: string | null;
  evalscope_version: string | null;
  storage_prefix: string | null;
  download_available: boolean;
}

export interface CursorPage<T> {
  items: T[];
  next_cursor: string | null;
  has_more: boolean;
}

export interface ImportDatasetRef {
  id: string;
  benchmark_name: string;
  pretty_name: string;
  source_dataset_id: string;
  dataset_hub: string;
}

export interface DatasetImportItem {
  id: string;
  dataset: ImportDatasetRef;
  status: ImportStatus;
  stage: ImportStage | null;
  progress: ImportProgress | null;
  job_name: string;
  error: ImportErrorInfo | null;
  retry_of_import_id: string | null;
  can_cancel: boolean;
  can_retry: boolean;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  updated_at: string;
}

export interface DatasetImportLogItem {
  sequence: number;
  occurred_at: string;
  level: "debug" | "info" | "warning" | "error";
  stage: string | null;
  message: string;
}

export interface DatasetImportLogsResponse {
  items: DatasetImportLogItem[];
  has_more: boolean;
}

export interface DatasetImportCreateRequest {
  benchmark_name: string;
  description?: string;
  tags?: string[];
}

export interface DatasetUpdateRequest {
  description?: string;
  tags?: string[];
}

export interface DownloadResponse {
  url: string;
  expires_at: string;
}

// 基础类型

export type DateTime = string;
export type DateOnly = string;
export type Url = string;
export type Sha256 = string;
export type Cursor = string;

export type UploadId = string;
export type DatasetImportId = string;
export type DatasetId = string;
export type DatasetIdOrSlug = string;
export type DatasetVersionId = string;
export type EvaluationMethodValidationId = string;
export type LeaderboardId = string;
export type LeaderboardIdOrSlug = string;
export type EvaluationTaskId = string;
export type EvaluationChildRunId = string;
export type EvaluationAttemptId = string;
export type EvaluationResultId = string;
export type ArtifactId = string;
export type RunnerCallbackToken = string;

export type JsonPrimitive = string | number | boolean | null;
export type JsonValue = JsonPrimitive | JsonObject | JsonValue[];

export interface JsonObject {
  [key: string]: JsonValue;
}

export interface CursorPageMeta {
  has_more: boolean;
  next_cursor: Cursor | null;
}

export interface CursorPage<T> extends CursorPageMeta {
  items: T[];
}

export interface NumberedPageMeta {
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
}

export interface NumberPage<T> extends NumberedPageMeta {
  items: T[];
}

export interface FieldError {
  path: string;
  code: string;
  message: string;
}

export interface DashboardSummary {
  dataset_count: number;
  dataset_version_count: number;
  leaderboard_count: number;
  ranked_model_count: number;
  running_task_count: number;
  running_processed_cases: number;
  today_succeeded_count: number;
  today_partially_succeeded_count: number;
  timezone: string;
  date: DateOnly;
}

export interface EvaluationTaskSummaryStats {
  running_count: number;
  queued_count: number;
  today_succeeded_count: number;
  today_partially_succeeded_count: number;
  timezone: string;
  date: DateOnly;
}

export type ErrorCode =
  | 'invalid_request'
  | 'validation_error'
  | 'method_not_allowed'
  | 'internal_error'
  | 'dataset_name_conflict'
  | 'dataset_version_conflict'
  | 'duplicate_dataset_version'
  | 'duplicate_dataset_content'
  | 'dataset_subset_mismatch'
  | 'source_revision_changed'
  | 'upload_not_ready'
  | 'unsupported_file_type'
  | 'dataset_schema_conflict'
  | 'evaluation_method_required'
  | 'evaluation_method_validation_failed'
  | 'method_type_disabled'
  | 'method_revision_conflict'
  | 'evaluation_already_active'
  | 'invalid_base_url'
  | 'invalid_header_name'
  | 'leaderboard_name_conflict'
  | 'leaderboard_dataset_duplicate'
  | 'revision_conflict'
  | 'idempotency_key_reused'
  | 'task_not_cancellable'
  | 'task_not_retryable'
  | 'runner_token_invalid'
  | 'runner_scope_forbidden'
  | 'runner_sequence_conflict'
  | 'attempt_not_current'
  | 'attempt_cancelling'
  | 'object_scope_forbidden'
  | 'source_unavailable'
  | 'artifact_not_ready'
  | 'resource_not_found'
  | 'leaderboard_deleted'
  | 'dependency_unavailable';

export interface ApiError {
  code: ErrorCode;
  message: string;
  field_errors: FieldError[];
  details: Record<string, unknown>;
  request_id: string;
}

export interface ProblemDetails {
  error: ApiError;
}

export interface PublicError {
  category?: string;
  code: string;
  message: string;
  retryable: boolean;
  http_status?: number;
  details?: Record<string, unknown>;
}

export interface EvaluationRunError {
  category: string;
  code: string;
  message: string;
  retryable: boolean;
}

export type DownloadKind =
  | 'original'
  | 'normalized'
  | 'manifest'
  | 'evalscope_report'
  | 'text_similarity_report'
  | 'model_outputs'
  | 'case_scores'
  | 'logs'
  | 'task_config'
  | 'html_report';

export interface DownloadItem {
  download_id?: string;
  kind?: DownloadKind;
  file_name: string;
  content_type: string;
  size_bytes: number;
  sha256: Sha256;
  download_url: Url;
  expires_at: DateTime;
}

// 上传与引入

export type UploadStatus = 'created' | 'uploading' | 'ready' | 'aborted';
export type UploadMode = 'single' | 'multipart';

export interface CreateUploadRequest {
  file_name: string;
  content_type: string;
  size_bytes: number;
  source_kind: 'dataset_original';
  sha256?: Sha256 | null;
}

export interface UploadPart {
  part_number: number;
  put_url: Url;
  required_headers?: Record<string, string> | null;
  expires_at: DateTime;
}

export interface UploadedPart {
  part_number: number;
  etag: string;
}

export interface CompleteUploadRequest {
  parts?: UploadedPart[] | null;
  sha256?: Sha256 | null;
}

export interface CreateUploadPartsRequest {
  part_numbers: number[];
}

export interface CreateUploadPartsResponse {
  parts: UploadPart[];
}

export interface UploadMultipart {
  upload_token: string;
  part_size: number;
  parts: UploadPart[];
}

export interface UploadSession {
  upload_id: UploadId;
  storage_key: string;
  file_name: string;
  content_type: string;
  size_bytes: number;
  source_sha256?: Sha256 | null;
  status: UploadStatus;
  upload_mode: UploadMode;
  put_url?: Url | null;
  put_url_expires_at?: DateTime | null;
  required_headers?: Record<string, string> | null;
  multipart?: UploadMultipart | null;
  error?: PublicError | null;
  created_at: DateTime;
  expires_at: DateTime;
  completed_at?: DateTime | null;
}

export interface CompletedUpload {
  upload_id: UploadId;
  status: 'ready';
  file_name: string;
  size_bytes: number;
  source_sha256: Sha256;
}

export type DatasetSourceType = 'upload' | 'huggingface' | 'modelscope';
export type RemoteDatasetProvider = 'huggingface' | 'modelscope';

export interface NewDatasetTarget {
  type: 'new_dataset';
  name: string;
  description: string;
  tags: string[];
}

export interface ExistingDatasetTarget {
  type: 'existing_dataset';
  dataset_id: DatasetId;
}

export type DatasetImportTarget = NewDatasetTarget | ExistingDatasetTarget;

export interface UploadDatasetSource {
  source_type: 'upload';
  upload_id: UploadId;
}

export interface RemoteDatasetSource {
  source_type: RemoteDatasetProvider;
  dataset_repo: string;
  config_name?: string | null;
  subset_key: string;
  requested_revision?: string | null;
  resolved_commit: string;
}

export type DatasetImportSource =
  | UploadDatasetSource
  | RemoteDatasetSource;

export interface DatasetSourceInspectionRequest {
  source_type: RemoteDatasetProvider;
  dataset_repo: string;
  requested_revision?: string | null;
}

export interface RemoteDatasetSplit {
  name: string;
  estimated_case_count: number | null;
  schema_preview: DatasetColumn[];
}

export interface RemoteDatasetSubset {
  subset_key: string;
  display_name: string;
  splits: RemoteDatasetSplit[];
}

export interface RemoteDatasetConfig {
  config_name: string;
  subsets: RemoteDatasetSubset[];
}

export interface DatasetSourceLicense {
  name: string;
  url?: Url;
}

export interface DatasetSourceInspection {
  source_type: RemoteDatasetProvider;
  dataset_repo: string;
  requested_revision: string | null;
  resolved_commit: string;
  configs: RemoteDatasetConfig[];
  license?: DatasetSourceLicense | null;
  source_url: Url;
}

export interface CreateDatasetImportRequest {
  target: DatasetImportTarget;
  version_label: string;
  source: DatasetImportSource;
}

export type DatasetImportStatus =
  | 'queued'
  | 'running'
  | 'succeeded'
  | 'failed'
  | 'cancelled';

export type DatasetImportStage =
  | 'resolving_source'
  | 'downloading'
  | 'validating'
  | 'normalizing'
  | 'publishing';

export interface DatasetImportProgress {
  processed: number;
  total: number;
  unit: string;
}

export type DatasetImportStageStatus =
  | 'pending'
  | 'running'
  | 'succeeded'
  | 'failed'
  | 'cancelled';

export interface DatasetImportStageRecord {
  name: DatasetImportStage;
  status: DatasetImportStageStatus;
  started_at?: DateTime | null;
  completed_at?: DateTime | null;
  message?: string | null;
}

export interface DatasetImportValidationSummary {
  case_count: number;
  split_counts: DatasetSplit[];
  column_count: number;
  source_sha256: Sha256;
  content_sha256: Sha256;
}

export interface DatasetImport {
  import_id: DatasetImportId;
  retry_of_import_id?: DatasetImportId | null;
  dataset_id?: DatasetId | null;
  dataset_name: string;
  version_id?: DatasetVersionId | null;
  version_label: string;
  source_type: DatasetSourceType;
  status: DatasetImportStatus;
  stage: DatasetImportStage;
  evaluation_method_status?: EvaluationMethodStatus | null;
  method_validation_status?: MethodValidationStatus | null;
  progress?: DatasetImportProgress | null;
  source?: DatasetImportSource;
  error?: PublicError | null;
  can_cancel: boolean;
  can_retry: boolean;
  stages?: DatasetImportStageRecord[];
  validation_summary?: DatasetImportValidationSummary | null;
  created_at: DateTime;
  started_at?: DateTime | null;
  completed_at?: DateTime | null;
  updated_at: DateTime;
}

export interface ListDatasetImportsQuery {
  cursor?: Cursor;
  limit?: number;
  status?: DatasetImportStatus;
  evaluation_method_status?: EvaluationMethodStatus;
  query?: string;
  sort?: '-created_at' | 'created_at';
}

export type DatasetImportPage = CursorPage<DatasetImport>;
export type DatasetImportListResponse = DatasetImportPage;

export type DatasetImportLogLevel = 'debug' | 'info' | 'warning' | 'error';

export interface DatasetImportLogEntry {
  log_id: string;
  timestamp: DateTime;
  level: DatasetImportLogLevel;
  stage: DatasetImportStage;
  message: string;
}

export interface ListDatasetImportLogsQuery {
  cursor?: Cursor;
  limit?: number;
}

export interface DatasetImportLogPage {
  items: DatasetImportLogEntry[];
  next_cursor: Cursor | null;
  has_more: boolean;
}

export interface DatasetImportLogEvent {
  event_id: string;
  event: 'log' | 'heartbeat' | 'stream_closed';
  occurred_at: DateTime;
  data: DatasetImportLogEntry | Record<string, unknown>;
}

// 评估集

export type EvaluationMethodStatus =
  | 'pending'
  | 'validating'
  | 'configured'
  | 'validation_failed';

export type MethodValidationStatus =
  | 'idle'
  | 'queued'
  | 'running'
  | 'succeeded'
  | 'failed';

export type DatasetTags = string[];

export interface DatasetTag {
  value: string;
  dataset_count: number;
}

export interface DatasetTagList {
  items: DatasetTag[];
}

export interface ListDatasetTagsQuery {
  query?: string;
  limit?: number;
}

export interface DatasetVersionPreview {
  version_id: DatasetVersionId;
  version_label: string;
}

export interface DatasetSummary {
  dataset_id: DatasetId;
  slug: string;
  name: string;
  description: string;
  tags: DatasetTags;
  version_count: number;
  version_preview: DatasetVersionPreview[];
  remaining_version_count: number;
  latest_version_id: DatasetVersionId;
  latest_version_label: string;
  source_types: DatasetSourceType[];
  latest_imported_at: DateTime;
  updated_at: DateTime;
}

export interface DatasetDetail extends DatasetSummary {
  subset_key: string;
  revision: number;
  created_at: DateTime;
}

export interface ListDatasetsQuery {
  cursor?: Cursor;
  limit?: number;
  query?: string;
  tag?: string[];
  source_type?: DatasetSourceType;
  evaluation_method_status?: EvaluationMethodStatus;
  sort?: '-latest_imported_at' | 'name' | '-name';
}

export type DatasetPage = CursorPage<DatasetSummary>;
export type DatasetListResponse = DatasetPage;

export interface DatasetOption {
  dataset_id: DatasetId;
  name: string;
  slug: string;
  subset_key: string;
  latest_version_label: string;
}

export interface ListDatasetOptionsQuery {
  cursor?: Cursor;
  limit?: number;
  query?: string;
}

export type DatasetOptionPage = CursorPage<DatasetOption>;
export type DatasetOptionsResponse = DatasetOptionPage;

export interface UpdateDatasetRequest {
  description: string;
  tags: string[];
  expected_revision: number;
}

export type DatasetSplitName = string;

export interface DatasetSplit {
  split: DatasetSplitName;
  case_count: number;
}

export interface UploadVersionSource {
  source_type: 'upload';
  upload_id: UploadId;
  file_name: string;
  source_sha256: Sha256;
}

export interface RemoteVersionSource {
  source_type: RemoteDatasetProvider;
  dataset_repo: string;
  config_name?: string | null;
  subset_key: string;
  requested_revision?: string | null;
  resolved_commit: string;
}

export type DatasetVersionSource = UploadVersionSource | RemoteVersionSource;

export interface DatasetVersionSummary {
  version_id: DatasetVersionId;
  dataset_id: DatasetId;
  version_label: string;
  subset_key: string;
  source_type: DatasetSourceType;
  source_ref: string;
  split_counts: DatasetSplit[];
  case_count: number;
  evaluation_case_count?: number | null;
  evaluation_method_status: EvaluationMethodStatus;
  method_validation_status: MethodValidationStatus;
  evaluation_method_type?: EvaluationMethodType | null;
  evaluation_method_name?: string | null;
  content_sha256: Sha256;
  imported_at: DateTime;
}

export interface DatasetSplitDetail {
  name: DatasetSplitName;
  case_count: number;
  columns: DatasetColumn[];
}

export interface DatasetVersionDetail extends DatasetVersionSummary {
  source: DatasetVersionSource;
  normalized_format: 'parquet';
  immutable: true;
  splits: DatasetSplitDetail[];
  active_evaluation_method?: EvaluationMethodRevision | null;
  candidate_evaluation_method?: EvaluationMethodValidation | null;
  manifest_download_available: boolean;
  original_download_available: boolean;
  normalized_download_available: boolean;
}

export interface ListDatasetVersionsQuery {
  cursor?: Cursor;
  limit?: number;
  sort?: '-imported_at' | 'imported_at';
}

export type DatasetVersionPage = CursorPage<DatasetVersionSummary>;
export type DatasetVersionListResponse = DatasetVersionPage;

export interface ListDatasetVersionOptionsQuery {
  cursor?: Cursor;
  limit?: number;
  query?: string;
  evaluation_ready: true;
  dataset_id?: DatasetId;
}

export type ListEvaluationReadyDatasetVersionsQuery =
  ListDatasetVersionOptionsQuery;

export interface DatasetVersionOption {
  dataset_id: DatasetId;
  dataset_name: string;
  dataset_slug: string;
  version_id: DatasetVersionId;
  version_label: string;
  subset_key: string;
  evaluation_case_count: number;
  evaluation_method_status: 'configured';
  score_label?: '得分';
  evaluation_method_type: EvaluationMethodType;
  evaluation_method_name: string;
  configured_at: DateTime;
  default_generation_config: GenerationConfig;
  override_schema: Record<string, unknown>;
}

export type DatasetVersionOptionPage = CursorPage<DatasetVersionOption>;
export type EvaluationReadyDatasetVersionListResponse = DatasetVersionOptionPage;

export type DatasetColumnType =
  | 'null'
  | 'boolean'
  | 'integer'
  | 'number'
  | 'string'
  | 'object'
  | 'array';

export interface DatasetColumn {
  key: string;
  data_type: DatasetColumnType;
  nullable: boolean;
  ordinal: number;
}

export interface DatasetCase {
  case_id: string;
  ordinal: number;
  values: Record<string, unknown>;
}

export interface ListDatasetCasesQuery {
  split: DatasetSplitName;
  page?: number;
  page_size?: number;
}

export interface DatasetCasePage extends NumberPage<DatasetCase> {
  dataset_id: DatasetId;
  version_id: DatasetVersionId;
  split: DatasetSplitName;
  columns: DatasetColumn[];
}

export type DatasetCasesResponse = DatasetCasePage;

export type DatasetDownloadVariant = 'original' | 'normalized' | 'manifest';

export interface CreateDatasetDownloadRequest {
  file_kind: 'original' | 'normalized' | 'manifest';
}

// 评估方法

export type EvaluationMethodType =
  | 'evalscope'
  | 'text_similarity'
  | 'evalscope_custom_plugin';

export type EvaluationMethodValidationStatus =
  | 'queued'
  | 'running'
  | 'succeeded'
  | 'failed';

export interface MetricDefinition {
  name: string;
  value_min: number;
  value_max: number;
  higher_is_better: boolean;
  score_minimum: 0;
  score_maximum: 100;
  score_higher_is_better: true;
}

export interface AdapterIncompatibility {
  code: string;
  message: string;
  fields: string[];
}

export interface EvalScopeAdapterOption {
  adapter_id: string;
  benchmark_name: string;
  display_name: string;
  description: string;
  adapter_kind: 'builtin' | 'general';
  compatible: boolean;
  incompatibilities: AdapterIncompatibility[];
  config_schema: Record<string, unknown>;
  default_config: Record<string, unknown>;
  eval_split: DatasetSplitName;
  train_split?: DatasetSplitName | null;
  primary_metric: MetricDefinition;
  evalscope_version: string;
  evaluation_version: string;
}

export type EvalScopeAdapterPage = CursorPage<EvalScopeAdapterOption>;

export interface ListEvalScopeAdaptersQuery {
  dataset_version_id: DatasetVersionId;
  query?: string;
  cursor?: Cursor;
  limit?: number;
}

export type TextSimilarityAlgorithm =
  | 'exact_match'
  | 'normalized_exact_match'
  | 'token_f1'
  | 'rouge_l'
  | 'levenshtein_ratio';

export interface TemplateTextInput {
  mode: 'template';
  prompt_template: string;
  system_prompt?: string | null;
}

export interface MessagesFieldTextInput {
  mode: 'messages_field';
  messages_field: string;
  system_prompt?: string | null;
}

export type TextSimilarityInput = TemplateTextInput | MessagesFieldTextInput;

export interface TextNormalization {
  unicode_normalization: 'none' | 'NFC' | 'NFKC';
  lowercase: boolean;
  trim: boolean;
  collapse_whitespace: boolean;
  remove_punctuation: boolean;
}

export type ReasoningEffort = string;

export interface GenerationConfig {
  temperature?: number;
  max_tokens?: number;
  top_p?: number;
  seed?: number;
  request_timeout?: number;
  eval_batch_size?: number;
  reasoning_effort?: ReasoningEffort;
  extra_body?: Record<string, unknown>;
}

export interface EvalScopeEvaluationMethodConfig {
  method_type: 'evalscope';
  adapter_id: string;
  config: Record<string, unknown>;
}

export interface EvalScopeEvaluationMethodRequest
  extends EvalScopeEvaluationMethodConfig {
  expected_method_revision: number;
}

export interface TextSimilarityEvaluationMethodConfig {
  method_type: 'text_similarity';
  algorithm_id: TextSimilarityAlgorithm;
  input: TextSimilarityInput;
  reference_fields: string[];
  multiple_reference_aggregation?: 'max';
  case_aggregation?: 'mean';
  normalization: TextNormalization;
  algorithm_config: Record<string, unknown>;
}

export interface GenericTextSimilarityMethodRequest
  extends TextSimilarityEvaluationMethodConfig {
  expected_method_revision: number;
}

export interface ScoreRange {
  min: 0;
  max: 100;
}

export interface TextSimilarityAlgorithmOption {
  algorithm_id: TextSimilarityAlgorithm;
  display_name: string;
  description: string;
  config_schema: Record<string, unknown>;
  score_range: ScoreRange;
  algorithm_version: string;
  package_digest: string;
}

export interface TextSimilarityAlgorithmList {
  items: TextSimilarityAlgorithmOption[];
}

export type EvaluationMethodCandidate =
  | EvalScopeEvaluationMethodConfig
  | TextSimilarityEvaluationMethodConfig;

export type ConfigureEvaluationMethodRequest =
  | EvalScopeEvaluationMethodRequest
  | GenericTextSimilarityMethodRequest;

export interface EvalScopeEvaluationMethodSnapshot
  extends EvalScopeEvaluationMethodConfig {
  evalscope_version: string;
  evaluation_version: string;
  runner_image_digest: string;
  primary_metric: MetricDefinition;
  eval_split: DatasetSplitName;
  train_split?: DatasetSplitName | null;
}

export interface GenericTextSimilarityMethodSnapshot
  extends TextSimilarityEvaluationMethodConfig {
  algorithm_version: string;
  package_digest: string;
  runner_image_digest: string;
  primary_metric: MetricDefinition;
  eval_split: DatasetSplitName;
}

export type EvaluationMethodConfig =
  | EvalScopeEvaluationMethodSnapshot
  | GenericTextSimilarityMethodSnapshot;

export interface EvaluationMethodRevision {
  method_revision_id: string;
  revision: number;
  method: EvaluationMethodConfig;
  configured_at: DateTime;
}

export interface MethodValidationError {
  case_id?: string | null;
  field?: string | null;
  code: string;
  message: string;
}

export interface EvaluationMethodValidation {
  validation_id: EvaluationMethodValidationId;
  dataset_version_id: DatasetVersionId;
  status: EvaluationMethodValidationStatus;
  candidate_method: EvaluationMethodCandidate;
  candidate_revision: number;
  active_method_revision?: number | null;
  processed_cases: number;
  total_cases: number;
  error_count: number;
  created_at: DateTime;
  started_at?: DateTime | null;
  completed_at?: DateTime | null;
  updated_at: DateTime;
}

export type MethodValidationErrorPage = NumberPage<MethodValidationError>;

export interface ListMethodValidationErrorsQuery {
  page?: number;
  page_size?: number;
}

export interface StreamEventsQuery {
  after?: string;
}

export interface EvaluationMethodValidationEvent {
  event_id: string;
  event: 'snapshot' | 'progress' | 'status_changed' | 'heartbeat';
  occurred_at: DateTime;
  validation_id: EvaluationMethodValidationId;
  data: Record<string, unknown>;
}

// 榜单

export interface LeaderboardDatasetRef {
  dataset_id: DatasetId;
  version_id: DatasetVersionId;
}

export interface LeaderboardDataset extends LeaderboardDatasetRef {
  dataset_name: string;
  version_label: string;
  evaluation_method_name: string;
}

export interface LeaderboardDatasetPreview extends LeaderboardDatasetRef {
  dataset_name: string;
  version_label: string;
}

export interface LeaderboardSummary {
  leaderboard_id: LeaderboardId;
  slug: string;
  name: string;
  description: string;
  ranked_model_count: number;
  partial_model_count: number;
  dataset_version_count: number;
  dataset_preview: LeaderboardDatasetPreview[];
  remaining_dataset_count: number;
  ranking_activity_at: DateTime;
  updated_at: DateTime;
}

export interface LeaderboardDetail extends LeaderboardSummary {
  revision: number;
  dataset_versions: LeaderboardDataset[];
  created_at: DateTime;
}

export interface ListLeaderboardsQuery {
  cursor?: Cursor;
  limit?: number;
  query?: string;
  sort?:
    | '-ranking_activity_at'
    | '-ranked_model_count'
    | '-dataset_version_count'
    | 'name'
    | '-name';
}

export type LeaderboardPage = CursorPage<LeaderboardSummary>;
export type LeaderboardListResponse = LeaderboardPage;

export interface CreateLeaderboardRequest {
  name: string;
  description: string;
  dataset_version_ids: DatasetVersionId[];
}

export interface UpdateLeaderboardRequest extends CreateLeaderboardRequest {
  expected_revision: number;
}

export interface LeaderboardDatasetScore {
  dataset_version_id: DatasetVersionId;
  score: number | null;
  result_id: EvaluationResultId | null;
  task_id: EvaluationTaskId | null;
  completed_at: DateTime | null;
}

export interface LeaderboardRanking {
  model_id: string;
  rank: number | null;
  average_score: number | null;
  result_count: number;
  required_result_count: number;
  complete: boolean;
  dataset_scores: LeaderboardDatasetScore[];
  latest_result_at: DateTime | null;
}

export interface ListLeaderboardRankingsQuery {
  cursor?: Cursor;
  limit?: number;
  query?: string;
}

export interface LeaderboardRankingPage
  extends CursorPage<LeaderboardRanking> {
  leaderboard_id: LeaderboardId;
  leaderboard_revision: number;
  dataset_columns: LeaderboardDatasetPreview[];
  calculated_at: DateTime;
}

export type LeaderboardRankingsResponse = LeaderboardRankingPage;

// 模型与评估任务

export interface HttpHeaderInput {
  name: string;
  value: string;
}

export interface MaskedHttpHeader {
  name: string;
  masked_value: string;
}

export interface ModelEndpointInput {
  model_id: string;
  base_url: Url;
  headers: HttpHeaderInput[];
}

export interface ModelEndpointSnapshot {
  model_id: string;
  base_url: Url;
  header_names: MaskedHttpHeader[];
  headers_configured: boolean;
}

export interface ValidateModelEndpointRequest extends ModelEndpointInput {
  request_timeout?: number;
}

export type ModelEndpointValidationStatus =
  | 'succeeded'
  | 'failed';

export interface ModelEndpointValidationResult {
  status: ModelEndpointValidationStatus;
  latency_ms?: number | null;
  response_model?: string | null;
  error?: PublicError | null;
  checked_at: DateTime;
}

export type ValidateModelEndpointResponse = ModelEndpointValidationResult;

export interface EvaluationDatasetRunRequest {
  dataset_version_id: DatasetVersionId;
  method_overrides?: Record<string, unknown>;
  generation_overrides?: GenerationConfig;
}

export interface CreateEvaluationTaskRequest {
  name: string;
  model: ModelEndpointInput;
  dataset_versions: EvaluationDatasetRunRequest[];
  generation_config: GenerationConfig;
}

export interface CreatedEvaluationChild {
  child_run_id: EvaluationChildRunId;
  display_id: string;
  dataset_version_id: DatasetVersionId;
  status: 'queued';
}

export interface CreateEvaluationTaskResponse {
  task_id: EvaluationTaskId;
  display_id: string;
  status: 'queued';
  children: CreatedEvaluationChild[];
  created_at: DateTime;
}

export type EvaluationTaskStatus =
  | 'queued'
  | 'running'
  | 'succeeded'
  | 'partially_succeeded'
  | 'failed'
  | 'cancelling'
  | 'cancelled';

export type EvaluationChildStatus =
  | 'queued'
  | 'scheduling'
  | 'running'
  | 'scoring'
  | 'saving_results'
  | 'waiting_retry'
  | 'succeeded'
  | 'failed'
  | 'cancelling'
  | 'cancelled';

export type EvaluationAttemptStatus =
  | 'queued'
  | 'scheduling'
  | 'running'
  | 'scoring'
  | 'saving_results'
  | 'waiting_retry'
  | 'succeeded'
  | 'failed'
  | 'cancelling'
  | 'cancelled';

export type EvaluationCaseStatus = 'succeeded' | 'scored_zero' | 'failed';

export interface DatasetScore {
  dataset_name: string;
  dataset_version_id: DatasetVersionId;
  version_label: string;
  status: EvaluationChildStatus;
  score: number | null;
  completed_at?: DateTime | null;
}

export interface EvaluationTaskCounts {
  total: number;
  queued: number;
  scheduling: number;
  running: number;
  scoring: number;
  saving_results: number;
  waiting_retry: number;
  succeeded: number;
  failed: number;
  cancelling: number;
  cancelled: number;
}

export interface EvaluationChildSummary {
  child_run_id: EvaluationChildRunId;
  display_id: string;
  dataset_id: DatasetId;
  dataset_name: string;
  dataset_version_id: DatasetVersionId;
  version_label: string;
  status: EvaluationChildStatus;
  processed_cases: number;
  requested_cases: number;
  succeeded_cases: number;
  zero_score_cases: number;
  errored_cases: number;
  percentage: number;
  current_attempt_id?: EvaluationAttemptId | null;
  attempt_count: number;
  score?: number | null;
  error?: EvaluationRunError | null;
  can_retry: boolean;
  created_at: DateTime;
  updated_at: DateTime;
  started_at?: DateTime | null;
  completed_at?: DateTime | null;
}

export interface EvaluationProgressSummary {
  processed_cases: number;
  requested_cases: number;
  succeeded_cases: number;
  zero_score_cases: number;
  errored_cases: number;
  percentage: number;
}

export interface EvaluationTaskSummary {
  task_id: EvaluationTaskId;
  display_id: string;
  name: string;
  model_id: string;
  status: EvaluationTaskStatus;
  progress: EvaluationProgressSummary;
  dataset_version_count: number;
  child_status_counts: EvaluationTaskCounts;
  scores: DatasetScore[];
  average_score: number | null;
  can_cancel: boolean;
  can_retry_unsuccessful: boolean;
  created_at: DateTime;
  updated_at: DateTime;
  completed_at?: DateTime | null;
}

export interface ListEvaluationTasksQuery {
  cursor?: Cursor;
  limit?: number;
  status?: EvaluationTaskStatus;
  query?: string;
  dataset_id?: DatasetId;
  sort?: '-created_at' | 'created_at' | '-updated_at';
}

export type EvaluationTaskPage = CursorPage<EvaluationTaskSummary>;
export type EvaluationTaskListResponse = EvaluationTaskPage;

export type EvaluationAttemptTrigger =
  | 'initial'
  | 'automatic_retry'
  | 'manual_retry';

export interface EvaluationAttempt {
  attempt_id: EvaluationAttemptId;
  attempt_number: number;
  trigger: EvaluationAttemptTrigger;
  status: EvaluationAttemptStatus;
  kubernetes_job_name?: string | null;
  error?: EvaluationRunError | null;
  created_at: DateTime;
  updated_at: DateTime;
  started_at?: DateTime | null;
  completed_at?: DateTime | null;
}

export interface EvaluationAttemptList extends CursorPageMeta {
  items: EvaluationAttempt[];
}

export interface ListEvaluationAttemptsQuery {
  cursor?: Cursor;
  limit?: number;
}

export type EvaluationArtifactType =
  | 'evalscope_report'
  | 'text_similarity_report'
  | 'html_report'
  | 'model_outputs'
  | 'case_scores'
  | 'logs'
  | 'task_config'
  | 'manifest';

export interface RunnerEventCommon {
  sequence: number;
  occurred_at: DateTime;
  type: 'progress' | 'log' | 'artifact' | 'completion';
}

export interface RunnerProgressEvent extends RunnerEventCommon {
  type: 'progress';
  stage: string;
  requested_cases: number;
  processed_cases: number;
  succeeded_cases: number;
  zero_score_cases: number;
  errored_cases: number;
}

export type RunnerLogSource = 'runner' | 'evalscope' | 'sandbox';

export interface RunnerLogEvent extends RunnerEventCommon {
  type: 'log';
  level: EvaluationLogLevel;
  source: RunnerLogSource;
  message: string;
}

export interface RunnerArtifactEvent extends RunnerEventCommon {
  type: 'artifact';
  artifact_type: EvaluationArtifactType;
  storage_key: string;
  file_name: string;
  sha256: Sha256;
  size_bytes: number;
  content_type: string;
}

export type RunnerCompletionStatus = 'succeeded' | 'failed' | 'cancelled';

export interface RunnerCompletionSucceededEvent extends RunnerEventCommon {
  type: 'completion';
  status: 'succeeded';
  metric_name: string;
  raw_metric_value: number;
  score: number;
  case_count: number;
  error: null;
}

export interface RunnerCompletionFailedEvent extends RunnerEventCommon {
  type: 'completion';
  status: 'failed';
  metric_name: null;
  raw_metric_value: null;
  score: null;
  case_count: number;
  error: PublicError;
}

export interface RunnerCompletionCancelledEvent extends RunnerEventCommon {
  type: 'completion';
  status: 'cancelled';
  metric_name: null;
  raw_metric_value: null;
  score: null;
  case_count: number;
  error: PublicError | null;
}

export type RunnerCompletionEvent =
  | RunnerCompletionSucceededEvent
  | RunnerCompletionFailedEvent
  | RunnerCompletionCancelledEvent;

export type RunnerEvent =
  | RunnerProgressEvent
  | RunnerLogEvent
  | RunnerArtifactEvent
  | RunnerCompletionEvent;

export interface RunnerEventBatchRequest {
  events: RunnerEvent[];
}

export interface RunnerEventBatchResponse {
  accepted_through_sequence: number;
  missing_sequences: number[];
  attempt_status: EvaluationAttemptStatus;
  updated_at: DateTime;
}

export interface EvaluationRetryAttempt extends EvaluationAttempt {
  child_run_id: EvaluationChildRunId;
  dataset_version_id: DatasetVersionId;
}

export interface EvaluationRetryAttemptList {
  items: EvaluationRetryAttempt[];
}

export interface EvaluationTaskDetail extends EvaluationTaskSummary {
  model: ModelEndpointSnapshot;
  generation_config: GenerationConfig;
  config_snapshot: Record<string, unknown>;
  children: EvaluationChildSummary[];
  started_at?: DateTime | null;
  cancel_requested_at?: DateTime | null;
}

export interface EvaluationChildProgress {
  child_run_id: EvaluationChildRunId;
  status: EvaluationChildStatus;
  processed_cases: number;
  requested_cases: number;
  succeeded_cases: number;
  zero_score_cases: number;
  errored_cases: number;
  percentage: number;
}

export interface EvaluationTaskProgress {
  task_id: EvaluationTaskId;
  status: EvaluationTaskStatus;
  processed_cases: number;
  requested_cases: number;
  succeeded_cases: number;
  zero_score_cases: number;
  errored_cases: number;
  percentage: number;
  children: EvaluationChildProgress[];
  updated_at: DateTime;
}

export type EvaluationTaskProgressResponse = EvaluationTaskProgress;

export interface ReuseEvaluationCredentials {
  headers_mode: 'reuse';
}

export interface ReplaceEvaluationCredentials {
  headers_mode: 'replace';
  headers: HttpHeaderInput[];
}

export type RetryEvaluationRequest =
  | ReuseEvaluationCredentials
  | ReplaceEvaluationCredentials;

export type EvaluationLogSource =
  | 'controller'
  | 'runner'
  | 'evalscope'
  | 'sandbox';

export type EvaluationLogLevel = 'debug' | 'info' | 'warning' | 'error';

export interface EvaluationLogEntry {
  log_id: string;
  timestamp: DateTime;
  level: EvaluationLogLevel;
  source: EvaluationLogSource;
  message: string;
  attempt_id: EvaluationAttemptId;
}

export interface ListEvaluationLogsQuery {
  attempt_id?: EvaluationAttemptId;
  cursor?: Cursor;
  limit?: number;
}

export interface EvaluationLogPage {
  items: EvaluationLogEntry[];
  next_cursor: Cursor | null;
  has_more: boolean;
}

export type EvaluationLogsResponse = EvaluationLogPage;

export interface EvaluationChildResult {
  result_id: EvaluationResultId | null;
  child_run_id: EvaluationChildRunId;
  dataset_version_id: DatasetVersionId;
  status: EvaluationChildStatus;
  score: number | null;
  metric_name: string | null;
  attempt_id?: EvaluationAttemptId | null;
  case_count?: number;
  zero_score_case_count?: number;
  completed_at: DateTime | null;
}

export interface EvaluationTaskResults {
  task_id: EvaluationTaskId;
  status: EvaluationTaskStatus;
  average_score: number | null;
  children: EvaluationChildResult[];
}

export type EvaluationResultsResponse = EvaluationTaskResults;

export interface EvaluationCaseResult {
  case_id: string;
  ordinal: number;
  dataset_values: Record<string, unknown>;
  model_output: unknown;
  score: number;
  status: EvaluationCaseStatus;
  error?: PublicError | null;
}

export interface ListEvaluationCaseResultsQuery {
  page?: number;
  page_size?: number;
  status?: EvaluationCaseStatus;
  query?: string;
}

export interface ResultColumn {
  key: string;
  label: string;
  data_type: DatasetColumnType;
}

export interface EvaluationCaseResultPage
  extends NumberPage<EvaluationCaseResult> {
  task_id: EvaluationTaskId;
  child_run_id: EvaluationChildRunId;
  dataset_columns: DatasetColumn[];
  result_columns: ResultColumn[];
}

export type EvaluationCaseResultsResponse = EvaluationCaseResultPage;

export type EvaluationArtifactKind = EvaluationArtifactType;

export interface EvaluationArtifact {
  artifact_id: ArtifactId;
  child_run_id: EvaluationChildRunId;
  attempt_id: EvaluationAttemptId;
  kind: EvaluationArtifactKind;
  file_name: string;
  content_type: string;
  size_bytes: number;
  sha256: Sha256;
  created_at: DateTime;
}

export interface EvaluationArtifactList extends CursorPageMeta {
  items: EvaluationArtifact[];
}

export interface ListEvaluationArtifactsQuery {
  child_run_id?: EvaluationChildRunId;
  attempt_id?: EvaluationAttemptId;
  cursor?: Cursor;
  limit?: number;
}

export type EvaluationArtifactsResponse = EvaluationArtifactList;

// SSE 事件

export interface SseStream<TEvent> {
  readonly content_type: 'text/event-stream';
  readonly parsed_event: TEvent;
}

export interface EvaluationTaskEvent {
  event_id: string;
  event:
    | 'task.updated'
    | 'child.updated'
    | 'attempt.created'
    | 'attempt.updated'
    | 'progress.updated'
    | 'result.available'
    | 'artifact.available'
    | 'heartbeat';
  occurred_at: DateTime;
  task_id: EvaluationTaskId;
  child_run_id?: EvaluationChildRunId | null;
  attempt_id?: EvaluationAttemptId | null;
  data: Record<string, unknown>;
}

export interface EvaluationLogEvent {
  event_id: string;
  event: 'log' | 'heartbeat' | 'stream_closed';
  occurred_at: DateTime;
  data: EvaluationLogEntry | Record<string, unknown>;
}

export type ApiSseEvent =
  | DatasetImportLogEvent
  | EvaluationMethodValidationEvent
  | EvaluationTaskEvent
  | EvaluationLogEvent;

// API 请求与响应

export interface IdempotencyHeaders {
  'Idempotency-Key': string;
}

export interface EventStreamHeaders {
  'Last-Event-ID'?: string;
}

export interface RunnerCallbackHeaders {
  'X-Runner-Callback-Token': RunnerCallbackToken;
}

export interface UploadPathParams {
  upload_id: UploadId;
}

export interface DatasetImportPathParams {
  import_id: DatasetImportId;
}

export interface DatasetPathParams {
  dataset_id: DatasetId;
}

export interface GetDatasetPathParams {
  dataset_id: DatasetIdOrSlug;
}

export interface DatasetVersionPathParams extends DatasetPathParams {
  version_id: DatasetVersionId;
}

export interface EvaluationMethodValidationPathParams {
  validation_id: EvaluationMethodValidationId;
}

export interface EvaluationTaskPathParams {
  task_id: EvaluationTaskId;
}

export interface EvaluationChildPathParams extends EvaluationTaskPathParams {
  child_run_id: EvaluationChildRunId;
}

export interface EvaluationArtifactPathParams {
  artifact_id: ArtifactId;
}

export interface EvaluationAttemptPathParams {
  attempt_id: EvaluationAttemptId;
}

export interface LeaderboardPathParams {
  leaderboard_id: LeaderboardId;
}

export interface GetLeaderboardPathParams {
  leaderboard_id: LeaderboardIdOrSlug;
}

export interface StreamDatasetImportLogsQuery {
  cursor?: Cursor;
}

export interface StreamEvaluationLogsQuery {
  attempt_id?: EvaluationAttemptId;
  cursor?: Cursor;
}

export interface DeleteLeaderboardQuery {
  expected_revision: number;
}

export interface ApiOperations {
  getDashboardSummary: {
    response: DashboardSummary;
  };
  createUpload: {
    headers: IdempotencyHeaders;
    body: CreateUploadRequest;
    response: UploadSession;
  };
  createUploadParts: {
    path: UploadPathParams;
    body: CreateUploadPartsRequest;
    response: CreateUploadPartsResponse;
  };
  completeUpload: {
    path: UploadPathParams;
    body: CompleteUploadRequest;
    response: CompletedUpload;
  };
  inspectDatasetSource: {
    body: DatasetSourceInspectionRequest;
    response: DatasetSourceInspection;
  };
  listDatasetImports: {
    query: ListDatasetImportsQuery;
    response: DatasetImportPage;
  };
  createDatasetImport: {
    headers: IdempotencyHeaders;
    body: CreateDatasetImportRequest;
    response: DatasetImport;
  };
  getDatasetImport: {
    path: DatasetImportPathParams;
    response: DatasetImport;
  };
  listDatasetImportLogs: {
    path: DatasetImportPathParams;
    query: ListDatasetImportLogsQuery;
    response: DatasetImportLogPage;
  };
  streamDatasetImportLogs: {
    path: DatasetImportPathParams;
    query: StreamDatasetImportLogsQuery;
    headers: EventStreamHeaders;
    response: SseStream<DatasetImportLogEvent>;
  };
  cancelDatasetImport: {
    path: DatasetImportPathParams;
    response: DatasetImport;
  };
  retryDatasetImport: {
    path: DatasetImportPathParams;
    headers: IdempotencyHeaders;
    response: DatasetImport;
  };
  listDatasets: {
    query: ListDatasetsQuery;
    response: DatasetPage;
  };
  listDatasetTags: {
    query: ListDatasetTagsQuery;
    response: DatasetTagList;
  };
  listDatasetOptions: {
    query: ListDatasetOptionsQuery;
    response: DatasetOptionPage;
  };
  getDataset: {
    path: GetDatasetPathParams;
    response: DatasetDetail;
  };
  updateDataset: {
    path: DatasetPathParams;
    body: UpdateDatasetRequest;
    response: DatasetDetail;
  };
  listDatasetVersions: {
    path: DatasetPathParams;
    query: ListDatasetVersionsQuery;
    response: DatasetVersionPage;
  };
  getDatasetVersion: {
    path: DatasetVersionPathParams;
    response: DatasetVersionDetail;
  };
  listDatasetCases: {
    path: DatasetVersionPathParams;
    query: ListDatasetCasesQuery;
    response: DatasetCasePage;
  };
  createDatasetVersionDownload: {
    path: DatasetVersionPathParams;
    body: CreateDatasetDownloadRequest;
    response: DownloadItem;
  };
  listDatasetVersionOptions: {
    query: ListDatasetVersionOptionsQuery;
    response: DatasetVersionOptionPage;
  };
  listEvalScopeAdapters: {
    query: ListEvalScopeAdaptersQuery;
    response: EvalScopeAdapterPage;
  };
  listTextSimilarityAlgorithms: {
    response: TextSimilarityAlgorithmList;
  };
  configureEvaluationMethod: {
    path: DatasetVersionPathParams;
    headers: IdempotencyHeaders;
    body: ConfigureEvaluationMethodRequest;
    response: EvaluationMethodValidation;
  };
  getEvaluationMethodValidation: {
    path: EvaluationMethodValidationPathParams;
    response: EvaluationMethodValidation;
  };
  listEvaluationMethodValidationErrors: {
    path: EvaluationMethodValidationPathParams;
    query: ListMethodValidationErrorsQuery;
    response: MethodValidationErrorPage;
  };
  streamEvaluationMethodValidationEvents: {
    path: EvaluationMethodValidationPathParams;
    query: StreamEventsQuery;
    headers: EventStreamHeaders;
    response: SseStream<EvaluationMethodValidationEvent>;
  };
  validateModelEndpoint: {
    body: ValidateModelEndpointRequest;
    response: ModelEndpointValidationResult;
  };
  listEvaluationTasks: {
    query: ListEvaluationTasksQuery;
    response: EvaluationTaskPage;
  };
  createEvaluationTask: {
    headers: IdempotencyHeaders;
    body: CreateEvaluationTaskRequest;
    response: CreateEvaluationTaskResponse;
  };
  getEvaluationTaskSummary: {
    response: EvaluationTaskSummaryStats;
  };
  getEvaluationTask: {
    path: EvaluationTaskPathParams;
    response: EvaluationTaskDetail;
  };
  getEvaluationTaskProgress: {
    path: EvaluationTaskPathParams;
    response: EvaluationTaskProgress;
  };
  streamEvaluationTaskEvents: {
    path: EvaluationTaskPathParams;
    query: StreamEventsQuery;
    headers: EventStreamHeaders;
    response: SseStream<EvaluationTaskEvent>;
  };
  listEvaluationChildAttempts: {
    path: EvaluationChildPathParams;
    query: ListEvaluationAttemptsQuery;
    response: EvaluationAttemptList;
  };
  listEvaluationChildLogs: {
    path: EvaluationChildPathParams;
    query: ListEvaluationLogsQuery;
    response: EvaluationLogPage;
  };
  streamEvaluationChildLogs: {
    path: EvaluationChildPathParams;
    query: StreamEvaluationLogsQuery;
    headers: EventStreamHeaders;
    response: SseStream<EvaluationLogEvent>;
  };
  getEvaluationTaskResults: {
    path: EvaluationTaskPathParams;
    response: EvaluationTaskResults;
  };
  listEvaluationCaseResults: {
    path: EvaluationChildPathParams;
    query: ListEvaluationCaseResultsQuery;
    response: EvaluationCaseResultPage;
  };
  listEvaluationTaskArtifacts: {
    path: EvaluationTaskPathParams;
    query: ListEvaluationArtifactsQuery;
    response: EvaluationArtifactList;
  };
  createEvaluationArtifactDownload: {
    path: EvaluationArtifactPathParams;
    response: DownloadItem;
  };
  createEvaluationAttemptEvents: {
    path: EvaluationAttemptPathParams;
    headers: RunnerCallbackHeaders;
    body: RunnerEventBatchRequest;
    response: RunnerEventBatchResponse;
  };
  cancelEvaluationTask: {
    path: EvaluationTaskPathParams;
    response: EvaluationTaskDetail;
  };
  retryEvaluationTask: {
    path: EvaluationTaskPathParams;
    headers: IdempotencyHeaders;
    body: RetryEvaluationRequest;
    response: EvaluationRetryAttemptList;
  };
  retryEvaluationChild: {
    path: EvaluationChildPathParams;
    headers: IdempotencyHeaders;
    body: RetryEvaluationRequest;
    response: EvaluationAttempt;
  };
  listLeaderboards: {
    query: ListLeaderboardsQuery;
    response: LeaderboardPage;
  };
  createLeaderboard: {
    headers: IdempotencyHeaders;
    body: CreateLeaderboardRequest;
    response: LeaderboardDetail;
  };
  getLeaderboard: {
    path: GetLeaderboardPathParams;
    response: LeaderboardDetail;
  };
  updateLeaderboard: {
    path: LeaderboardPathParams;
    body: UpdateLeaderboardRequest;
    response: LeaderboardDetail;
  };
  deleteLeaderboard: {
    path: LeaderboardPathParams;
    query: DeleteLeaderboardQuery;
    response: void;
  };
  listLeaderboardRankings: {
    path: LeaderboardPathParams;
    query: ListLeaderboardRankingsQuery;
    response: LeaderboardRankingPage;
  };
}

export type ApiOperationId = keyof ApiOperations;

export type ApiOperationRequest<T extends ApiOperationId> = Omit<
  ApiOperations[T],
  'response'
>;

export type ApiOperationResponse<T extends ApiOperationId> =
  ApiOperations[T]['response'];

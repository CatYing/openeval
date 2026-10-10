import { http } from "./client";
import type {
  AttemptLogItem,
  ConnectionTestRequest,
  ConnectionTestResponse,
  EvaluationRunItem,
  EvaluationTaskCreateRequest,
  EvaluationTaskDetail,
  EvaluationTaskItem,
  EvaluationTasksSummary,
  RetryRequest,
  RunArtifactKind,
  SampleResultPage,
} from "./evaluation-types";
import type { CursorPage, DownloadResponse } from "./types";

export type TaskListQuery = {
  status?: string;
  dataset_id?: string;
  query?: string;
  sort?: string;
  cursor?: string | null;
  limit?: number;
};

export type SampleListQuery = {
  status?: string;
  query?: string;
  page?: number;
  page_size?: number;
};

export const evaluationsApi = {
  testConnection(payload: ConnectionTestRequest): Promise<ConnectionTestResponse> {
    return http.post("/api/v1/evaluation-connections/test", payload);
  },
  create(payload: EvaluationTaskCreateRequest): Promise<EvaluationTaskDetail> {
    return http.post("/api/v1/evaluation-tasks", payload);
  },
  list(params: TaskListQuery): Promise<CursorPage<EvaluationTaskItem>> {
    return http.get("/api/v1/evaluation-tasks", params);
  },
  summary(): Promise<EvaluationTasksSummary> {
    return http.get("/api/v1/evaluation-tasks/summary");
  },
  get(taskId: string): Promise<EvaluationTaskDetail> {
    return http.get(`/api/v1/evaluation-tasks/${taskId}`);
  },
  cancel(taskId: string): Promise<EvaluationTaskDetail> {
    return http.post(`/api/v1/evaluation-tasks/${taskId}/cancel`);
  },
  retry(taskId: string, payload: RetryRequest): Promise<EvaluationTaskDetail> {
    return http.post(`/api/v1/evaluation-tasks/${taskId}/retry`, payload);
  },
  cancelRun(runId: string): Promise<EvaluationRunItem> {
    return http.post(`/api/v1/evaluation-runs/${runId}/cancel`);
  },
  retryRun(runId: string, payload: RetryRequest): Promise<EvaluationRunItem> {
    return http.post(`/api/v1/evaluation-runs/${runId}/retry`, payload);
  },
  attemptLogs(runId: string, attemptId: string, afterSequence = 0): Promise<{ items: AttemptLogItem[]; has_more: boolean }> {
    return http.get(`/api/v1/evaluation-runs/${runId}/attempts/${attemptId}/logs`, {
      after_sequence: afterSequence,
      limit: 5000,
    });
  },
  samples(runId: string, params: SampleListQuery): Promise<SampleResultPage> {
    return http.get(`/api/v1/evaluation-runs/${runId}/samples`, params);
  },
  download(runId: string, file: RunArtifactKind): Promise<DownloadResponse> {
    return http.post(`/api/v1/evaluation-runs/${runId}/downloads`, { file });
  },
};

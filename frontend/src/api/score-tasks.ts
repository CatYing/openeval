import { http } from "./client";
import type { ScoreTaskCreateRequest, ScoreTaskItem, ScoreTaskPage, ScoreTaskUpdateRequest } from "./score-task-types";

export type ScoreTaskListQuery = {
  query?: string;
  dataset_id?: string;
  cursor?: string | null;
  limit?: number;
};

export const scoreTasksApi = {
  list(params: ScoreTaskListQuery): Promise<ScoreTaskPage> {
    return http.get("/api/v1/score-tasks", params);
  },
  create(payload: ScoreTaskCreateRequest): Promise<ScoreTaskItem> {
    return http.post("/api/v1/score-tasks", payload);
  },
  get(taskId: string): Promise<ScoreTaskItem> {
    return http.get(`/api/v1/score-tasks/${taskId}`);
  },
  update(taskId: string, payload: ScoreTaskUpdateRequest): Promise<ScoreTaskItem> {
    return http.put(`/api/v1/score-tasks/${taskId}`, payload);
  },
  delete(taskId: string): Promise<void> {
    return http.delete(`/api/v1/score-tasks/${taskId}`);
  },
};

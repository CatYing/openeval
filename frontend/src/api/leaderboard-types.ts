export type LeaderboardSort = "activity" | "models" | "datasets" | "name";

export interface LeaderboardDatasetRef {
  id: string;
  benchmark_name: string;
  pretty_name: string;
  sample_count: number | null;
  primary_metric: string | null;
}

export interface LeaderboardWriteRequest {
  name: string;
  description: string;
  dataset_ids: string[];
}

export interface LeaderboardItem {
  id: string;
  name: string;
  description: string;
  dataset_count: number;
  ranked_model_count: number;
  partial_model_count: number;
  dataset_preview: LeaderboardDatasetRef[];
  remaining_dataset_count: number;
  ranking_activity_at: string;
  created_at: string;
  updated_at: string;
}

export interface LeaderboardDetail extends LeaderboardItem {
  datasets: LeaderboardDatasetRef[];
}

export interface LeaderboardPage {
  items: LeaderboardItem[];
  next_cursor: string | null;
  has_more: boolean;
  total_items: number;
}

export interface DatasetScore {
  dataset_id: string;
  score: number | null;
  run_id: string | null;
  task_id: string | null;
  source: "evaluation" | "manual" | null;
  score_task_id: string | null;
  completed_at: string | null;
}

export interface RankingItem {
  model_id: string;
  rank: number | null;
  average_score: number | null;
  result_count: number;
  required_result_count: number;
  complete: boolean;
  dataset_scores: DatasetScore[];
  latest_result_at: string | null;
}

export interface RankingsResponse {
  leaderboard_id: string;
  dataset_columns: LeaderboardDatasetRef[];
  items: RankingItem[];
  next_cursor: string | null;
  has_more: boolean;
  total_models: number;
  calculated_at: string;
}

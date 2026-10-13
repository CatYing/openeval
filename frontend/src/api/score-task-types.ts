export interface ScoreEntryItem {
  id: string;
  dataset_id: string;
  benchmark_name: string;
  pretty_name: string;
  score: number;
  source_url: string;
  created_at: string;
  updated_at: string;
}

export interface ScoreTaskItem {
  id: string;
  name: string;
  model_id: string;
  entry_count: number;
  average_score: number | null;
  entries: ScoreEntryItem[];
  created_at: string;
  updated_at: string;
}

export interface ScoreTaskPage {
  items: ScoreTaskItem[];
  next_cursor: string | null;
  has_more: boolean;
  total_items: number;
}

export interface ScoreEntryInput {
  dataset_id: string;
  score: number;
  source_url: string;
}

export interface ScoreTaskCreateRequest {
  name: string;
  model_id: string;
  entries: ScoreEntryInput[];
}

export interface ScoreTaskUpdateRequest {
  name: string;
  entries: ScoreEntryInput[];
}

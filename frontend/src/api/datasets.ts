import { http } from "./client";
import type {
  BenchmarkCatalogDetail,
  BenchmarkCatalogItem,
  CursorPage,
  DatasetDetail,
  DatasetImportCreateRequest,
  DatasetImportItem,
  DatasetImportLogsResponse,
  DatasetSummary,
  DatasetUpdateRequest,
  DownloadResponse,
} from "./types";

export type DatasetListQuery = {
  query?: string;
  tag?: string;
  status?: string;
  evaluation_enabled?: string;
  cursor?: string | null;
  limit?: number;
};

export type ImportListQuery = {
  query?: string;
  status?: string;
  cursor?: string | null;
  limit?: number;
};

export const catalogApi = {
  list(query?: string): Promise<{ items: BenchmarkCatalogItem[] }> {
    return http.get("/api/v1/evalscope/benchmarks", { query });
  },
  get(benchmarkName: string): Promise<BenchmarkCatalogDetail> {
    return http.get(`/api/v1/evalscope/benchmarks/${encodeURIComponent(benchmarkName)}`);
  },
};

export const datasetsApi = {
  list(params: DatasetListQuery): Promise<CursorPage<DatasetSummary>> {
    return http.get("/api/v1/datasets", params);
  },
  tags(): Promise<{ tags: string[] }> {
    return http.get("/api/v1/dataset-tags");
  },
  get(datasetId: string): Promise<DatasetDetail> {
    return http.get(`/api/v1/datasets/${datasetId}`);
  },
  update(datasetId: string, payload: DatasetUpdateRequest): Promise<DatasetDetail> {
    return http.patch(`/api/v1/datasets/${datasetId}`, payload);
  },
  download(datasetId: string): Promise<DownloadResponse> {
    return http.post(`/api/v1/datasets/${datasetId}/downloads`, { file: "manifest" });
  },
  delete(datasetId: string): Promise<void> {
    return http.delete(`/api/v1/datasets/${datasetId}`);
  },
};

export const importsApi = {
  create(payload: DatasetImportCreateRequest): Promise<DatasetImportItem> {
    return http.post("/api/v1/dataset-imports", payload);
  },
  list(params: ImportListQuery): Promise<CursorPage<DatasetImportItem>> {
    return http.get("/api/v1/dataset-imports", params);
  },
  get(importId: string): Promise<DatasetImportItem> {
    return http.get(`/api/v1/dataset-imports/${importId}`);
  },
  logs(importId: string, afterSequence = 0): Promise<DatasetImportLogsResponse> {
    return http.get(`/api/v1/dataset-imports/${importId}/logs`, { after_sequence: afterSequence, limit: 5000 });
  },
  cancel(importId: string): Promise<DatasetImportItem> {
    return http.post(`/api/v1/dataset-imports/${importId}/cancel`);
  },
  retry(importId: string): Promise<DatasetImportItem> {
    return http.post(`/api/v1/dataset-imports/${importId}/retry`);
  },
};

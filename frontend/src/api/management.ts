import { http } from "./client";
import type {
  BenchmarkManagementDetail,
  BenchmarkManagementItem,
  BenchmarkSettingsInput,
  CheckResult,
  JudgeProfile,
  JudgeProfileInput,
  SandboxProfile,
  SandboxProfileInput,
} from "./management-types";

export type BenchmarkListQuery = {
  query?: string;
  scoring?: string;
  sandbox?: string;
  enabled?: string;
};

export const managementApi = {
  listBenchmarks(params: BenchmarkListQuery): Promise<{ evalscope_version: string; items: BenchmarkManagementItem[] }> {
    return http.get("/api/v1/benchmarks", params);
  },
  getBenchmark(name: string): Promise<BenchmarkManagementDetail> {
    return http.get(`/api/v1/benchmarks/${encodeURIComponent(name)}`);
  },
  updateSettings(name: string, payload: BenchmarkSettingsInput): Promise<BenchmarkManagementDetail> {
    return http.patch(`/api/v1/benchmarks/${encodeURIComponent(name)}/settings`, payload);
  },
  listJudgeProfiles(): Promise<JudgeProfile[]> {
    return http.get("/api/v1/judge-profiles");
  },
  createJudgeProfile(payload: JudgeProfileInput): Promise<JudgeProfile> {
    return http.post("/api/v1/judge-profiles", payload);
  },
  updateJudgeProfile(id: string, payload: Partial<JudgeProfileInput>): Promise<JudgeProfile> {
    return http.patch(`/api/v1/judge-profiles/${id}`, payload);
  },
  deleteJudgeProfile(id: string): Promise<void> {
    return http.delete(`/api/v1/judge-profiles/${id}`);
  },
  testJudgeProfile(id: string): Promise<CheckResult> {
    return http.post(`/api/v1/judge-profiles/${id}/test`);
  },
  listSandboxProfiles(): Promise<SandboxProfile[]> {
    return http.get("/api/v1/sandbox-profiles");
  },
  createSandboxProfile(payload: SandboxProfileInput): Promise<SandboxProfile> {
    return http.post("/api/v1/sandbox-profiles", payload);
  },
  updateSandboxProfile(id: string, payload: Partial<SandboxProfileInput> & { clear_check_url?: boolean; clear_pool_size?: boolean }): Promise<SandboxProfile> {
    return http.patch(`/api/v1/sandbox-profiles/${id}`, payload);
  },
  deleteSandboxProfile(id: string): Promise<void> {
    return http.delete(`/api/v1/sandbox-profiles/${id}`);
  },
  checkSandboxProfile(id: string): Promise<CheckResult> {
    return http.post(`/api/v1/sandbox-profiles/${id}/check`);
  },
};

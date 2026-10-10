import { http } from "./client";
import type {
  LeaderboardDetail,
  LeaderboardPage,
  LeaderboardSort,
  LeaderboardWriteRequest,
  RankingsResponse,
} from "./leaderboard-types";

export type LeaderboardListQuery = {
  query?: string;
  sort?: LeaderboardSort;
  cursor?: string | null;
  limit?: number;
};

export type RankingQuery = {
  query?: string;
  cursor?: string | null;
  limit?: number;
};

export const leaderboardsApi = {
  list(params: LeaderboardListQuery): Promise<LeaderboardPage> {
    return http.get("/api/v1/leaderboards", params);
  },
  create(payload: LeaderboardWriteRequest): Promise<LeaderboardDetail> {
    return http.post("/api/v1/leaderboards", payload);
  },
  get(leaderboardId: string): Promise<LeaderboardDetail> {
    return http.get(`/api/v1/leaderboards/${leaderboardId}`);
  },
  update(leaderboardId: string, payload: LeaderboardWriteRequest): Promise<LeaderboardDetail> {
    return http.put(`/api/v1/leaderboards/${leaderboardId}`, payload);
  },
  delete(leaderboardId: string): Promise<void> {
    return http.delete(`/api/v1/leaderboards/${leaderboardId}`);
  },
  rankings(leaderboardId: string, params: RankingQuery): Promise<RankingsResponse> {
    return http.get(`/api/v1/leaderboards/${leaderboardId}/rankings`, params);
  },
};

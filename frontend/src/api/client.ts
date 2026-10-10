import type { ApiErrorBody } from "./types";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;

  constructor(status: number, code: string, message: string, details: Record<string, unknown>) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

type Query = Record<string, string | number | null | undefined>;

function buildUrl(path: string, query?: Query): string {
  if (!query) {
    return path;
  }
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null && value !== "") {
      params.set(key, String(value));
    }
  }
  const encoded = params.toString();
  return encoded ? `${path}?${encoded}` : path;
}

async function request<T>(method: string, path: string, query?: Query, body?: unknown): Promise<T> {
  const response = await fetch(buildUrl(path, query), {
    method,
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const payload = (await response.json()) as ApiErrorBody;
    throw new ApiError(response.status, payload.error.code, payload.error.message, payload.error.details);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export const http = {
  get<T>(path: string, query?: Query): Promise<T> {
    return request<T>("GET", path, query);
  },
  post<T>(path: string, body?: unknown): Promise<T> {
    return request<T>("POST", path, undefined, body ?? {});
  },
  patch<T>(path: string, body: unknown): Promise<T> {
    return request<T>("PATCH", path, undefined, body);
  },
  put<T>(path: string, body: unknown): Promise<T> {
    return request<T>("PUT", path, undefined, body);
  },
  delete<T>(path: string): Promise<T> {
    return request<T>("DELETE", path);
  },
};

import type { ExtraHeader } from "./api/evaluation-types";

const RESERVED = new Set(["host", "content-length", "connection", "authorization"]);

export function validateHeaders(headers: ExtraHeader[]): string | null {
  const seen = new Set<string>();
  for (const header of headers) {
    const name = header.name.trim();
    const value = header.value;
    if (!name && !value) {
      continue;
    }
    if (!name || !value) {
      return "Header 名称和值需要同时填写";
    }
    if (RESERVED.has(name.toLowerCase())) {
      return `Header ${name} 由系统管理，不能自定义`;
    }
    if (/\s/.test(name)) {
      return "Header 名称不能包含空白字符";
    }
    if (seen.has(name.toLowerCase())) {
      return `Header ${name} 重复`;
    }
    seen.add(name.toLowerCase());
  }
  return null;
}

export function cleanHeaders(headers: ExtraHeader[]): ExtraHeader[] {
  return headers
    .map((header) => ({ name: header.name.trim(), value: header.value }))
    .filter((header) => header.name && header.value);
}

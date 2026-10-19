import type {
  EvaluationStage,
  RunArtifactKind,
  RunStatus,
  SampleResultKind,
  TaskStatus,
} from "./api/evaluation-types";
import type { JudgeAggregation, JudgeStrategy, PositionSwap, SandboxMode, ScoringPolicy } from "./api/management-types";
import type { DatasetStatus, ImportStage, ImportStatus } from "./api/types";

export type StatusTone = "success" | "running" | "pending" | "partial" | "failed" | "cancelled" | "neutral";

export const IMPORT_STATUS_LABELS: Record<ImportStatus, { label: string; tone: StatusTone }> = {
  queued: { label: "等待处理", tone: "pending" },
  running: { label: "运行中", tone: "running" },
  succeeded: { label: "成功", tone: "success" },
  failed: { label: "失败", tone: "failed" },
  cancelled: { label: "已取消", tone: "cancelled" },
};

export const DATASET_STATUS_LABELS: Record<DatasetStatus, { label: string; tone: StatusTone }> = {
  importing: { label: "引入中", tone: "running" },
  ready: { label: "已引入", tone: "success" },
  failed: { label: "引入失败", tone: "failed" },
};

export const IMPORT_STAGE_LABELS: Record<ImportStage, string> = {
  resolving_source: "解析来源",
  downloading: "下载快照",
  validating: "校验数据",
  uploading: "上传存储",
  publishing: "发布结果",
};

export const HUB_LABELS: Record<string, string> = {
  modelscope: "ModelScope",
  huggingface: "Hugging Face",
  local: "本地",
};

// 评测对象：evalscope adapter 类别，值为 llm / vlm / agent / aigc
export const SUBJECT_LABELS: Record<string, string> = {
  llm: "LLM",
  vlm: "VLM",
  agent: "Agent",
  aigc: "AIGC",
};

export function subjectLabel(value: string): string {
  return SUBJECT_LABELS[value] ?? value;
}

export function hubLabel(hub: string): string {
  return HUB_LABELS[hub] ?? hub;
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) {
    return "—";
  }
  const date = new Date(value);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

// 相对时间：一小时内按分钟，一天内按小时，一周内按天，更早显示完整日期
export function formatRelativeTime(value: string | null | undefined, now: Date = new Date()): string {
  if (!value) {
    return "—";
  }
  const seconds = Math.round((now.getTime() - new Date(value).getTime()) / 1000);
  if (seconds < 60) {
    return "刚刚";
  }
  if (seconds < 3600) {
    return `${Math.floor(seconds / 60)} 分钟前`;
  }
  if (seconds < 86400) {
    return `${Math.floor(seconds / 3600)} 小时前`;
  }
  if (seconds < 86400 * 2) {
    return "昨天";
  }
  if (seconds < 86400 * 7) {
    return `${Math.floor(seconds / 86400)} 天前`;
  }
  return formatDateTime(value);
}

export function formatBytes(value: number | null | undefined): string {
  if (value === null || value === undefined) {
    return "—";
  }
  const units = ["B", "KB", "MB", "GB"];
  let size = value;
  let index = 0;
  while (size >= 1024 && index < units.length - 1) {
    size /= 1024;
    index += 1;
  }
  return `${size.toFixed(index === 0 ? 0 : 1)} ${units[index]}`;
}

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined) {
    return "—";
  }
  return value.toLocaleString("zh-CN");
}

export function metricNames(metricList: unknown[]): string[] {
  return metricList.map((metric) => {
    if (typeof metric === "string") {
      return metric;
    }
    if (metric && typeof metric === "object") {
      return Object.keys(metric as Record<string, unknown>).join(", ");
    }
    return String(metric);
  });
}

export const TASK_STATUS_LABELS: Record<TaskStatus, { label: string; tone: StatusTone }> = {
  queued: { label: "等待调度", tone: "pending" },
  running: { label: "运行中", tone: "running" },
  succeeded: { label: "成功", tone: "success" },
  partial: { label: "部分成功", tone: "partial" },
  failed: { label: "失败", tone: "failed" },
  cancelled: { label: "已取消", tone: "cancelled" },
};

export const RUN_STATUS_LABELS: Record<RunStatus, { label: string; tone: StatusTone }> = {
  queued: { label: "等待调度", tone: "pending" },
  running: { label: "运行中", tone: "running" },
  succeeded: { label: "成功", tone: "success" },
  failed: { label: "失败", tone: "failed" },
  cancelled: { label: "已取消", tone: "cancelled" },
};

export const EVALUATION_STAGE_LABELS: Record<EvaluationStage, string> = {
  preparing: "准备数据",
  evaluating: "评估中",
  uploading: "上传结果",
  publishing: "发布结果",
};

export const SAMPLE_RESULT_LABELS: Record<SampleResultKind, { label: string; tone: StatusTone }> = {
  passed: { label: "通过", tone: "success" },
  partial: { label: "未通过", tone: "pending" },
  failed: { label: "失败", tone: "failed" },
};

export const ARTIFACT_LABELS: Record<RunArtifactKind, { label: string; format: string }> = {
  report: { label: "EvalScope 报告", format: "JSON" },
  predictions: { label: "模型输出", format: "JSONL" },
  reviews: { label: "逐样本评分", format: "JSONL" },
  log: { label: "执行日志", format: "TXT" },
  config: { label: "任务配置", format: "YAML" },
};

export function formatScore(value: number | null | undefined): string {
  if (value === null || value === undefined) {
    return "—";
  }
  return value.toFixed(2);
}

export function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) {
    return "—";
  }
  const total = Math.max(0, Math.round(seconds));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const rest = total % 60;
  if (hours > 0) {
    return `${hours} 小时 ${minutes} 分`;
  }
  if (minutes > 0) {
    return `${minutes} 分 ${rest} 秒`;
  }
  return `${rest} 秒`;
}

export function normalizeTagsText(text: string): string[] {
  return text
    .split(/[,，]/)
    .map((tag) => tag.trim())
    .filter((tag) => tag.length > 0);
}

export const SCORING_LABELS: Record<ScoringPolicy, { label: string; tone: StatusTone }> = {
  rule_default: { label: "规则判分", tone: "neutral" },
  judge_default: { label: "默认裁判", tone: "pending" },
  judge_only: { label: "必须裁判", tone: "partial" },
};

export const SANDBOX_MODE_LABELS: Record<SandboxMode, { label: string; tone: StatusTone }> = {
  none: { label: "无需沙箱", tone: "neutral" },
  optional: { label: "沙箱可选", tone: "pending" },
  required: { label: "沙箱必需", tone: "partial" },
};

export const JUDGE_STRATEGY_LABELS: Record<JudgeStrategy, string> = {
  auto: "自动（按 benchmark 默认）",
  rule: "规则判分",
  llm: "裁判模型判分",
  llm_recall: "规则优先，失败时用裁判",
};

export const JUDGE_AGGREGATION_LABELS: Record<JudgeAggregation, string> = {
  mean: "平均",
  median: "中位数",
  majority_vote: "多数投票",
};

export const POSITION_SWAP_LABELS: Record<PositionSwap, string> = {
  auto: "自动",
  on: "开启",
  off: "关闭",
};

export const EVAL_TYPE_LABELS: Record<string, string> = {
  openai_api: "OpenAI Chat Completions",
  openai_responses_api: "OpenAI Responses",
  anthropic_api: "Anthropic Messages",
  litellm: "LiteLLM",
};

export function checkResultText(ok: boolean | null, message: string | null, at: string | null): string {
  if (ok === null) {
    return "未测试";
  }
  return `${ok ? "成功" : "失败"} · ${formatDateTime(at)}${message ? ` · ${message}` : ""}`;
}

export function cellText(value: unknown): string {
  if (value === null || value === undefined) {
    return "";
  }
  if (typeof value === "string") {
    return value;
  }
  return JSON.stringify(value, null, 2);
}

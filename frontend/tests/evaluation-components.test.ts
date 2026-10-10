import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";
import DatasetPicker from "../src/components/DatasetPicker.vue";
import GenerationConfigFields from "../src/components/GenerationConfigFields.vue";
import HeaderListEditor from "../src/components/HeaderListEditor.vue";
import { cleanHeaders, validateHeaders } from "../src/headers";
import ProgressBar from "../src/components/ProgressBar.vue";
import RunTable from "../src/components/RunTable.vue";
import type { EvaluationRunItem } from "../src/api/evaluation-types";
import { emptyGenerationConfig } from "../src/api/evaluation-types";
import type { DatasetSummary } from "../src/api/types";
import { formatDuration, formatScore } from "../src/labels";

const router = createRouter({ history: createMemoryHistory(), routes: [{ path: "/:pathMatch(.*)*", component: { template: "<div />" } }] });

function dataset(overrides: Partial<DatasetSummary>): DatasetSummary {
  return {
    id: "d1",
    benchmark_name: "aime26",
    pretty_name: "AIME-2026",
    description: "",
    tags: ["Math"],
    source_dataset_id: "evalscope/aime26",
    dataset_hub: "modelscope",
    eval_split: "test",
    metric_list: [{ accuracy: { numeric: true } }],
    primary_metric: null,
    category: "llm",
    status: "ready",
    sample_count: 30,
    total_size_bytes: 100,
    imported_at: null,
    latest_import: null,
    evaluation_enabled: true,
    created_at: "2026-09-18T00:00:00Z",
    updated_at: "2026-09-18T00:00:00Z",
    ...overrides,
  };
}

function run(overrides: Partial<EvaluationRunItem>): EvaluationRunItem {
  return {
    id: "r1",
    task_id: "t1",
    dataset: { id: "d1", benchmark_name: "aime26", pretty_name: "AIME-2026" },
    status: "running",
    attempt_count: 1,
    current_attempt: {
      id: "a1",
      attempt_number: 1,
      status: "running",
      stage: "evaluating",
      progress: { processed: 12, total: 30 },
      job_name: "evaluation-x",
      error: null,
      resume_from_attempt_id: null,
      artifacts_uploaded: false,
      created_at: "2026-09-18T00:00:00Z",
      dispatched_at: null,
      started_at: null,
      completed_at: null,
    },
    attempts: [],
    overrides: {},
    judge_profile: null,
    judge_policy: null,
    sandbox_profile: null,
    extra_params: {},
    sample_total: 30,
    sample_processed: 12,
    sample_errored: 0,
    score: null,
    primary_metric: null,
    metrics: null,
    execution_summary: null,
    perf_summary: null,
    artifact_kinds: [],
    evalscope_version: null,
    duration_seconds: 125,
    can_cancel: true,
    can_retry: false,
    can_resume: false,
    created_at: "2026-09-18T00:00:00Z",
    started_at: null,
    completed_at: null,
    ...overrides,
  };
}

describe("HeaderListEditor", () => {
  it("validates reserved names, pairs and duplicates", () => {
    expect(validateHeaders([{ name: "Authorization", value: "x" }])).toContain("由系统管理");
    expect(validateHeaders([{ name: "X-A", value: "" }])).toBe("Header 名称和值需要同时填写");
    expect(validateHeaders([{ name: "X-A", value: "1" }, { name: "x-a", value: "2" }])).toContain("重复");
    expect(validateHeaders([{ name: "", value: "" }, { name: "X-B", value: "2" }])).toBeNull();
    expect(cleanHeaders([{ name: " X-B ", value: "2" }, { name: "", value: "" }])).toEqual([{ name: "X-B", value: "2" }]);
  });

  it("emits updates when adding and editing rows", async () => {
    const wrapper = mount(HeaderListEditor, { props: { modelValue: [{ name: "X-A", value: "1" }] } });
    await wrapper.findAll("button").find((button) => button.text() === "添加 Header")!.trigger("click");
    const emitted = wrapper.emitted("update:modelValue")!;
    expect(emitted[0]![0]).toEqual([{ name: "X-A", value: "1" }, { name: "", value: "" }]);
    expect(wrapper.find("input[type=password]").exists()).toBe(true);
  });
});

describe("GenerationConfigFields", () => {
  it("emits numeric values and reports invalid extra body", async () => {
    const wrapper = mount(GenerationConfigFields, {
      props: { modelValue: emptyGenerationConfig(), mode: "override", idPrefix: "o" },
    });
    expect(wrapper.find("#o-temperature").attributes("placeholder")).toBe("使用公共值");
    await wrapper.find("#o-max-tokens").setValue("2048");
    expect(wrapper.emitted("update:modelValue")![0]![0]).toMatchObject({ max_tokens: 2048 });
    await wrapper.find("#o-extra-body").setValue("[1]");
    expect(wrapper.emitted("update:valid")!.at(-1)![0]).toBe(false);
    await wrapper.find("#o-extra-body").setValue('{"enable_thinking": false}');
    expect(wrapper.emitted("update:valid")!.at(-1)![0]).toBe(true);
  });
});

describe("DatasetPicker", () => {
  it("disables selected datasets and emits chosen ones", async () => {
    const wrapper = mount(DatasetPicker, {
      props: {
        datasets: [dataset({}), dataset({ id: "d2", benchmark_name: "ifeval", pretty_name: "IFEval" })],
        selectedIds: ["d1"],
      },
    });
    const boxes = wrapper.findAll("input[type=checkbox]");
    expect(boxes[0]!.attributes("disabled")).toBeDefined();
    await wrapper.find(".button.primary").trigger("click");
    expect(wrapper.find("[role=alert]").exists()).toBe(true);
    await boxes[1]!.setValue(true);
    await wrapper.find(".button.primary").trigger("click");
    expect(wrapper.emitted("add")![0]![0]).toMatchObject([{ id: "d2" }]);
  });
});

describe("RunTable and formatting", () => {
  it("renders progress, status, errors and actions", async () => {
    const wrapper = mount(RunTable, {
      global: { plugins: [router] },
      props: {
        runs: [
          run({}),
          run({
            id: "r2",
            status: "failed",
            score: null,
            can_cancel: false,
            can_retry: true,
            sample_errored: 3,
            current_attempt: { ...run({}).current_attempt!, status: "failed", error: { code: "job_failed", message: "boom" } },
          }),
          run({ id: "r3", status: "succeeded", score: 86.42, can_cancel: false }),
          run({ id: "r4", status: "succeeded", score: 92, can_cancel: false, can_resume: true, sample_errored: 5, sample_processed: 25 }),
        ],
      },
    });
    const rows = wrapper.findAll("tbody tr");
    expect(rows[0]!.text()).toContain("评估中");
    expect(rows[0]!.find(".progress-label").text()).toContain("12 / 30");
    expect(rows[0]!.find("button.danger").exists()).toBe(true);
    expect(rows[1]!.text()).toContain("job_failed：boom");
    expect(rows[1]!.text()).toContain("3 个样本请求失败");
    await rows[1]!.find("button.small").trigger("click");
    expect(wrapper.emitted("retry")![0]![0]).toMatchObject({ id: "r2" });
    expect(rows[2]!.find(".score").text()).toBe("86.42");
    expect(rows[2]!.text()).not.toContain("断点续评");
    await rows[2]!.find("button.text-link").trigger("click");
    expect(wrapper.emitted("results")![0]![0]).toMatchObject({ id: "r3" });
    const resume = rows[3]!.findAll("button.small").find((button) => button.text() === "断点续评");
    expect(resume).toBeDefined();
    await resume!.trigger("click");
    expect(wrapper.emitted("resume")![0]![0]).toMatchObject({ id: "r4" });
  });

  it("formats progress, score and duration", () => {
    const bar = mount(ProgressBar, { props: { processed: 612, total: 1138 } });
    expect(bar.text()).toContain("53.8%");
    expect(formatScore(92.678)).toBe("92.68");
    expect(formatScore(null)).toBe("—");
    expect(formatDuration(738)).toBe("12 分 18 秒");
    expect(formatDuration(3700)).toBe("1 小时 1 分");
  });
});

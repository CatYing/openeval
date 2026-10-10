import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";
import BenchmarkCatalogPicker from "../src/components/BenchmarkCatalogPicker.vue";
import ImportTaskTable from "../src/components/ImportTaskTable.vue";
import StatusBadge from "../src/components/StatusBadge.vue";
import Tabs from "../src/components/Tabs.vue";
import type { BenchmarkCatalogItem, DatasetImportItem } from "../src/api/types";
import { formatBytes, metricNames, normalizeTagsText } from "../src/labels";

function catalogItem(overrides: Partial<BenchmarkCatalogItem>): BenchmarkCatalogItem {
  return {
    benchmark_name: "aime26",
    pretty_name: "AIME-2026",
    category: "llm",
    tags: ["Math"],
    dataset_id: "evalscope/aime26",
    eval_split: "test",
    metric_list: [{ accuracy: { numeric: true } }],
    primary_metric: null,
    sample_count: 30,
    enabled: true,
    dataset: null,
    scoring_policy: "rule_default",
    sandbox_mode: "none",
    snapshot_compatible: true,
    pip_requirements: [],
    disabled_reason: null,
    ...overrides,
  };
}

function importItem(overrides: Partial<DatasetImportItem>): DatasetImportItem {
  return {
    id: "11111111-1111-4111-8111-111111111111",
    dataset: {
      id: "22222222-2222-4222-8222-222222222222",
      benchmark_name: "aime26",
      pretty_name: "AIME-2026",
      source_dataset_id: "evalscope/aime26",
      dataset_hub: "modelscope",
    },
    status: "running",
    stage: "uploading",
    progress: { processed: 2, total: 5, unit: "files" },
    job_name: "dataset-import-abc",
    error: null,
    retry_of_import_id: null,
    can_cancel: true,
    can_retry: false,
    created_at: "2026-09-18T10:00:00Z",
    started_at: null,
    completed_at: null,
    updated_at: "2026-09-18T10:00:00Z",
    ...overrides,
  };
}

const router = createRouter({ history: createMemoryHistory(), routes: [{ path: "/:pathMatch(.*)*", component: { template: "<div />" } }] });

describe("StatusBadge", () => {
  it("renders label and tone class", () => {
    const wrapper = mount(StatusBadge, { props: { label: "运行中", tone: "running" } });
    expect(wrapper.text()).toBe("运行中");
    expect(wrapper.classes()).toContain("running");
  });
});

describe("Tabs", () => {
  it("disables tabs and emits selection", async () => {
    const wrapper = mount(Tabs, {
      props: {
        modelValue: "a",
        label: "t",
        tabs: [
          { key: "a", label: "A" },
          { key: "b", label: "B", disabled: true, hint: "暂未开放" },
        ],
      },
    });
    const buttons = wrapper.findAll("button");
    expect(buttons[1]!.attributes("disabled")).toBeDefined();
    expect(buttons[1]!.attributes("title")).toBe("暂未开放");
    await buttons[0]!.trigger("click");
    expect(wrapper.emitted("update:modelValue")).toEqual([["a"]]);
  });
});

describe("BenchmarkCatalogPicker", () => {
  it("disables benchmarks that are not enabled and emits selection", async () => {
    const wrapper = mount(BenchmarkCatalogPicker, {
      props: {
        selected: null,
        items: [
          catalogItem({}),
          catalogItem({ benchmark_name: "mmlu", pretty_name: "MMLU", enabled: false }),
          catalogItem({
            benchmark_name: "ifeval",
            pretty_name: "IFEval",
            dataset: { id: "x", status: "ready" },
            pip_requirements: ["langdetect", "nltk"],
          }),
          catalogItem({
            benchmark_name: "swe_bench_verified",
            pretty_name: "SWE-bench Verified",
            enabled: false,
            snapshot_compatible: false,
            disabled_reason: "无法用快照方式引入：需要第二个 oracle 数据集与逐样本 Docker 镜像",
          }),
        ],
      },
    });
    const options = wrapper.findAll("[role=option]");
    expect(options).toHaveLength(4);
    expect(options[0]!.text()).toContain("规则判分");
    // 未允许发起评估不影响引入，只有快照不兼容的项置灰
    expect(options[1]!.attributes("disabled")).toBeUndefined();
    expect(options[1]!.text()).not.toContain("尚未");
    expect(options[2]!.text()).toContain("可用于评估");
    expect(options[2]!.text()).toContain("2 个额外依赖");
    expect(options[3]!.attributes("disabled")).toBeDefined();
    expect(options[3]!.text()).toContain("不支持快照");
    expect(options[3]!.text()).toContain("无法用快照方式引入");
    await options[0]!.trigger("click");
    expect(wrapper.emitted("select")).toEqual([["aime26"]]);

    await wrapper.find("input[type=search]").setValue("ifeval");
    expect(wrapper.findAll("[role=option]")).toHaveLength(1);
  });
});

describe("ImportTaskTable", () => {
  it("shows progress, status and action buttons", async () => {
    const wrapper = mount(ImportTaskTable, {
      global: { plugins: [router] },
      props: {
        items: [
          importItem({}),
          importItem({
            id: "33333333-3333-4333-8333-333333333333",
            status: "failed",
            stage: "downloading",
            progress: null,
            can_cancel: false,
            can_retry: true,
            error: { code: "downloading_failed", message: "网络不可达" },
          }),
        ],
      },
    });
    const rows = wrapper.findAll("tbody tr");
    expect(rows).toHaveLength(2);
    expect(rows[0]!.text()).toContain("上传存储 2 / 5 files");
    expect(rows[0]!.find(".status").text()).toBe("运行中");
    expect(rows[0]!.find("button.danger").exists()).toBe(true);
    expect(rows[1]!.find(".status").text()).toBe("失败");
    expect(rows[1]!.text()).toContain("downloading_failed：网络不可达");
    await rows[1]!.find("button.small").trigger("click");
    expect(wrapper.emitted("retry")![0]![0]).toMatchObject({ id: "33333333-3333-4333-8333-333333333333" });
    await rows[0]!.find("button.danger").trigger("click");
    expect(wrapper.emitted("cancel")![0]![0]).toMatchObject({ id: "11111111-1111-4111-8111-111111111111" });
  });
});

describe("labels", () => {
  it("formats metrics, bytes and tags", () => {
    expect(metricNames([{ accuracy: { numeric: true } }, "prompt_level_strict"])).toEqual(["accuracy", "prompt_level_strict"]);
    expect(formatBytes(13101)).toBe("12.8 KB");
    expect(formatBytes(null)).toBe("—");
    expect(normalizeTagsText(" Math ,Reasoning，，math")).toEqual(["Math", "Reasoning", "math"]);
  });
});

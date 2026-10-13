import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import { createMemoryHistory, createRouter } from "vue-router";
import type { LeaderboardDatasetRef, RankingItem } from "../src/api/leaderboard-types";
import type { DatasetSummary } from "../src/api/types";
import LeaderboardDatasetSelector from "../src/components/LeaderboardDatasetSelector.vue";
import RankingTable from "../src/components/RankingTable.vue";
import { formatRelativeTime } from "../src/labels";

const router = createRouter({ history: createMemoryHistory(), routes: [{ path: "/:pathMatch(.*)*", component: { template: "<div />" } }] });

const columns: LeaderboardDatasetRef[] = [
  { id: "d1", benchmark_name: "aime26", pretty_name: "AIME-2026", sample_count: 30, primary_metric: "accuracy" },
  { id: "d2", benchmark_name: "ifeval", pretty_name: "IFEval", sample_count: 541, primary_metric: null },
];

function item(overrides: Partial<RankingItem>): RankingItem {
  return {
    model_id: "model-a",
    rank: 1,
    average_score: 87.5,
    result_count: 2,
    required_result_count: 2,
    complete: true,
    dataset_scores: [
      {
        dataset_id: "d1",
        score: 90,
        run_id: "r1",
        task_id: "t1",
        source: "evaluation",
        score_task_id: null,
        completed_at: "2026-09-20T01:00:00Z",
      },
      {
        dataset_id: "d2",
        score: 85,
        run_id: "r2",
        task_id: "t2",
        source: "evaluation",
        score_task_id: null,
        completed_at: "2026-09-20T02:00:00Z",
      },
    ],
    latest_result_at: "2026-09-20T02:00:00Z",
    ...overrides,
  };
}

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

describe("RankingTable", () => {
  it("renders ranks, score links, ties and partial models", async () => {
    const wrapper = mount(RankingTable, {
      global: { plugins: [router] },
      props: {
        columns,
        items: [
          item({}),
          item({ model_id: "model-b", rank: 2, average_score: 80 }),
          item({ model_id: "model-c", rank: 2, average_score: 80 }),
          item({
            model_id: "model-d",
            rank: null,
            average_score: null,
            result_count: 1,
            complete: false,
            dataset_scores: [
              {
                dataset_id: "d1",
                score: 70,
                run_id: "r9",
                task_id: "t9",
                source: "evaluation",
                score_task_id: null,
                completed_at: "2026-09-19T00:00:00Z",
              },
              {
                dataset_id: "d2",
                score: null,
                run_id: null,
                task_id: null,
                source: null,
                score_task_id: null,
                completed_at: null,
              },
            ],
            latest_result_at: "2026-09-19T00:00:00Z",
          }),
        ],
      },
    });
    const headers = wrapper.findAll("th").map((node) => node.text());
    expect(headers).toEqual(["排名", "模型 ID", "AIME-2026", "IFEval", "平均得分", "最近结果"]);
    const rows = wrapper.findAll("tbody tr");
    expect(rows).toHaveLength(4);
    expect(rows[0]!.find(".rank").classes()).toContain("first");
    expect(rows[1]!.find(".rank").classes()).toContain("second");
    expect(rows[2]!.find(".rank").text()).toBe("2");
    expect(rows[0]!.find(".score").text()).toBe("87.50");
    const links = rows[0]!.findAll("a");
    expect(links[0]!.attributes("href")).toBe("/evaluations/t1");
    expect(links[0]!.text()).toBe("90.00");
    expect(links[2]!.attributes("href")).toBe("/evaluations/t2");
    expect(rows[3]!.find(".rank").exists()).toBe(false);
    expect(rows[3]!.text()).toContain("缺少 IFEval");
    expect(rows[3]!.text()).toContain("缺少结果");
    expect(rows[3]!.findAll(".empty-score")).toHaveLength(3);
  });

  it("shows an empty message without items", () => {
    const wrapper = mount(RankingTable, { global: { plugins: [router] }, props: { columns, items: [] } });
    expect(wrapper.text()).toContain("还没有模型在这些评估集上产生成功结果");
  });

  it("renders manual entries with the score task link", () => {
    const wrapper = mount(RankingTable, {
      global: { plugins: [router] },
      props: {
        columns,
        items: [
          item({
            dataset_scores: [
              {
                dataset_id: "d1",
                score: 90,
                run_id: null,
                task_id: null,
                source: "manual",
                score_task_id: "st1",
                completed_at: "2026-09-20T03:00:00Z",
              },
              {
                dataset_id: "d2",
                score: 85,
                run_id: "r2",
                task_id: "t2",
                source: "evaluation",
                score_task_id: null,
                completed_at: "2026-09-20T02:00:00Z",
              },
            ],
            latest_result_at: "2026-09-20T03:00:00Z",
          }),
        ],
      },
    });
    const row = wrapper.findAll("tbody tr")[0]!;
    const cells = row.findAll("td");
    const manualLink = cells[2]!.find("a.text-link");
    expect(manualLink!.attributes("href")).toBe("/score-tasks/st1");
    expect(manualLink!.text()).toContain("录入");
    expect(cells[3]!.find("a")!.attributes("href")).toBe("/evaluations/t2");
    // 最近结果列同样链接到成绩任务
    expect(cells[5]!.find("a")!.attributes("href")).toBe("/score-tasks/st1");
  });
});

describe("LeaderboardDatasetSelector", () => {
  it("lists selected datasets in order and toggles selection", async () => {
    const datasets = [dataset({}), dataset({ id: "d2", benchmark_name: "ifeval", pretty_name: "IFEval", tags: ["Instruction"] })];
    const wrapper = mount(LeaderboardDatasetSelector, { props: { datasets, modelValue: ["d2"] } });
    const selected = wrapper.findAll("[data-selected-item]");
    expect(selected).toHaveLength(1);
    expect(selected[0]!.text()).toContain("IFEval");
    const boxes = wrapper.findAll("input[type=checkbox]");
    expect((boxes[1]!.element as HTMLInputElement).checked).toBe(true);
    await boxes[0]!.setValue(true);
    expect(wrapper.emitted("update:modelValue")![0]![0]).toEqual(["d2", "d1"]);
    await selected[0]!.find("button").trigger("click");
    expect(wrapper.emitted("update:modelValue")![1]![0]).toEqual([]);
    await wrapper.find("input[type=search]").setValue("instruction");
    expect(wrapper.findAll("input[type=checkbox]")).toHaveLength(1);
  });

  it("shows a hint when nothing is selected", () => {
    const wrapper = mount(LeaderboardDatasetSelector, { props: { datasets: [dataset({})], modelValue: [] } });
    expect(wrapper.find("[data-empty-selection]").exists()).toBe(true);
  });
});

describe("formatRelativeTime", () => {
  it("maps ages to relative labels", () => {
    const now = new Date("2026-09-20T12:00:00Z");
    expect(formatRelativeTime("2026-09-20T11:59:30Z", now)).toBe("刚刚");
    expect(formatRelativeTime("2026-09-20T11:52:00Z", now)).toBe("8 分钟前");
    expect(formatRelativeTime("2026-09-20T09:00:00Z", now)).toBe("3 小时前");
    expect(formatRelativeTime("2026-09-19T06:00:00Z", now)).toBe("昨天");
    expect(formatRelativeTime("2026-09-16T12:00:00Z", now)).toBe("4 天前");
    expect(formatRelativeTime("2026-08-01T12:00:00Z", now)).toMatch(/^2026-08-01/);
    expect(formatRelativeTime(null, now)).toBe("—");
  });
});

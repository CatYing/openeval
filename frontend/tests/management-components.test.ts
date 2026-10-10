import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type {
  BenchmarkManagementDetail,
  BenchmarkManagementItem,
  BenchmarkSettingsInput,
  JudgeProfile,
  SandboxProfile,
} from "../src/api/management-types";
import { emptyOverrides } from "../src/api/evaluation-types";
import type { DatasetSummary } from "../src/api/types";
import BenchmarkSettingsPanel from "../src/components/BenchmarkSettingsPanel.vue";
import ExtraParamsEditor from "../src/components/ExtraParamsEditor.vue";
import RequirementBadges from "../src/components/RequirementBadges.vue";
import SelectedDatasetList from "../src/components/SelectedDatasetList.vue";
import { parseJsonObject } from "../src/json-object";
import { missingRequirement, usesJudge } from "../src/selected-dataset";

type ItemOverrides = Omit<Partial<BenchmarkManagementItem>, "requirements"> & { requirements?: Partial<BenchmarkManagementItem["requirements"]> };

function item(overrides: ItemOverrides): BenchmarkManagementItem {
  const { requirements, ...rest } = overrides;
  return {
    name: "simple_qa",
    pretty_name: "SimpleQA",
    tags: ["Knowledge"],
    dataset_id: "evalscope/SimpleQA",
    subset_count: 1,
    eval_split: "test",
    train_split: null,
    few_shot_num: 0,
    metric_names: ["is_correct"],
    primary_metric: "is_correct",
    sample_count: 4326,
    requirements: {
      scoring_policy: "judge_only",
      judge_required: true,
      judge_by_default: false,
      has_judge_definition: true,
      supports_position_swap: false,
      sandbox_mode: "none",
      sandbox_image: null,
      review_timeout: null,
      pip_requirements: [],
      import_modules: [],
      nltk_resources: [],
      custom_loader: [],
      split_as_subset: false,
      reformat_subset: false,
      snapshot_compatible: true,
      limitation: null,
      ...requirements,
    },
    settings: {
      enabled: false,
      judge_profile: null,
      judge_policy: null,
      sandbox_profile: null,
      extra_params: {},
      subset_list: null,
      notes: "",
      updated_at: null,
    },
    dataset: null,
    can_enable: false,
    enable_blockers: ["需要先设置默认裁判模型"],
    ...rest,
  };
}

type DetailOverrides = ItemOverrides & {
  extra_params_spec?: BenchmarkManagementDetail["extra_params_spec"];
  subset_list?: string[];
  default_subsets?: string[];
  effective_subsets?: string[];
};

function detail(overrides: DetailOverrides): BenchmarkManagementDetail {
  const { extra_params_spec, subset_list, default_subsets, effective_subsets, ...rest } = overrides;
  return {
    ...item(rest),
    description: "",
    subset_list: subset_list ?? ["default"],
    default_subsets: default_subsets ?? [],
    effective_subsets: effective_subsets ?? ["default"],
    default_subset: "default",
    prompt_template: null,
    system_prompt: null,
    metric_list: ["is_correct"],
    aggregation: "mean",
    evaluation_version: "1.11.0",
    extra_params_spec: extra_params_spec ?? {},
    sandbox_config: {},
    readme_zh: "",
    sample_example: null,
  };
}

const judge: JudgeProfile = {
  id: "j1",
  name: "默认裁判",
  model_id: "qwen3-max",
  base_url: "https://judge.example.com/v1",
  eval_type: "openai_api",
  api_key_configured: true,
  generation_config: {},
  model_args: {},
  last_test_at: null,
  last_test_ok: null,
  last_test_message: null,
  created_at: "2026-09-18T00:00:00Z",
  updated_at: "2026-09-18T00:00:00Z",
};

const sandbox: SandboxProfile = {
  id: "s1",
  name: "本机沙箱",
  engine: "docker",
  base_url: "http://host.docker.internal:1234",
  check_url: null,
  api_key_configured: true,
  request_timeout: 600,
  default_config: {},
  pool_size: null,
  last_check_at: null,
  last_check_ok: null,
  last_check_message: null,
  created_at: "2026-09-18T00:00:00Z",
  updated_at: "2026-09-18T00:00:00Z",
};

const SPEC = {
  version: { type: "str", description: "版本", value: "Consensus", choices: ["Consensus", "Hard", "All"] },
  include_multi_modal: { type: "bool", description: "含图片题", value: true },
  max_turns: { type: "int", description: "最大轮数", value: 3 },
  needles: { type: "list[str]", description: "插入文本", value: ["a"] },
};

describe("RequirementBadges", () => {
  it("maps scoring, sandbox, dependencies and snapshot flags", () => {
    const wrapper = mount(RequirementBadges, {
      props: { scoringPolicy: "judge_default", sandboxMode: "required", pipRequirements: ["a", "b"], snapshotCompatible: false },
    });
    const labels = wrapper.findAll(".status").map((node) => node.text());
    expect(labels).toEqual(["默认裁判", "沙箱必需", "2 个额外依赖", "不支持快照"]);
    const compact = mount(RequirementBadges, {
      props: { scoringPolicy: "rule_default", sandboxMode: "none", pipRequirements: [], snapshotCompatible: true, compact: true },
    });
    expect(compact.findAll(".status").map((node) => node.text())).toEqual(["规则判分"]);
  });
});

describe("ExtraParamsEditor", () => {
  it("renders fields by spec and emits only user-set values", async () => {
    const wrapper = mount(ExtraParamsEditor, { props: { spec: SPEC, modelValue: {}, idPrefix: "x" } });
    const version = wrapper.find("#x-version");
    expect(version.element.tagName).toBe("SELECT");
    expect(version.findAll("option").map((node) => node.text())).toEqual(["使用默认值（Consensus）", "Consensus", "Hard", "All"]);
    expect(wrapper.find("#x-include_multi_modal").element.tagName).toBe("SELECT");
    expect(wrapper.find("#x-max_turns").attributes("type")).toBe("number");
    expect(wrapper.find("#x-needles").element.tagName).toBe("TEXTAREA");

    await version.setValue("Hard");
    expect(wrapper.emitted("update:modelValue")![0]![0]).toEqual({ version: "Hard" });
    await wrapper.find("#x-include_multi_modal").setValue("false");
    expect(wrapper.emitted("update:modelValue")![1]![0]).toEqual({ include_multi_modal: false });
    await wrapper.find("#x-max_turns").setValue("2");
    expect(wrapper.emitted("update:modelValue")![2]![0]).toEqual({ max_turns: 2 });
    await wrapper.find("#x-max_turns").setValue("");
    expect(wrapper.emitted("update:modelValue")![3]![0]).toEqual({});

    await wrapper.find("#x-needles").setValue("[not json");
    expect(wrapper.emitted("update:valid")!.at(-1)).toEqual([false]);
    expect(wrapper.text()).toContain("必须是合法的 JSON");
    await wrapper.find("#x-needles").setValue('["b"]');
    expect(wrapper.emitted("update:valid")!.at(-1)).toEqual([true]);
    expect(wrapper.emitted("update:modelValue")!.at(-1)![0]).toEqual({ needles: ["b"] });
  });

  it("removes a value when the choice returns to default", async () => {
    const wrapper = mount(ExtraParamsEditor, { props: { spec: SPEC, modelValue: { version: "Hard" }, idPrefix: "y" } });
    expect((wrapper.find("#y-version").element as HTMLSelectElement).value).toBe("Hard");
    await wrapper.find("#y-version").setValue("");
    expect(wrapper.emitted("update:modelValue")![0]![0]).toEqual({});
  });
});

describe("BenchmarkSettingsPanel", () => {
  it("blocks enabling a judge-only benchmark without a judge profile", async () => {
    const wrapper = mount(BenchmarkSettingsPanel, { props: { detail: detail({}), judgeProfiles: [judge], sandboxProfiles: [] } });
    expect(wrapper.text()).toContain("允许评估前需要：需要先设置默认裁判模型");
    const strategy = wrapper.find("#setting-policy-strategy");
    expect(strategy.findAll("option").filter((node) => node.attributes("disabled") !== undefined).map((node) => node.attributes("value"))).toEqual([
      "rule",
      "llm_recall",
    ]);
    await wrapper.find("input[type=checkbox]").setValue(true);
    await wrapper.find("form").trigger("submit");
    expect(wrapper.find("[role=alert]").text()).toContain("需要裁判模型");
    expect(wrapper.emitted("save")).toBeUndefined();

    await wrapper.find("#setting-judge-profile").setValue("j1");
    await strategy.setValue("llm");
    await wrapper.find("form").trigger("submit");
    const payload = wrapper.emitted("save")![0]![0] as BenchmarkSettingsInput;
    expect(payload).toMatchObject({ enabled: true, judge_profile_id: "j1", extra_params: {}, notes: "" });
    expect(payload.judge_policy).toMatchObject({ strategy: "llm", repeats: 1 });
    expect(payload.sandbox_profile_id).toBeUndefined();
  });

  it("requires a sandbox for sandbox-required benchmarks and clears when unset", async () => {
    const wrapper = mount(BenchmarkSettingsPanel, {
      props: {
        detail: detail({
          name: "mbpp",
          pretty_name: "MBPP",
          requirements: { scoring_policy: "rule_default", judge_required: false, has_judge_definition: false, sandbox_mode: "required", sandbox_image: "python:3.11-slim" },
          enable_blockers: ["需要先设置默认沙箱服务"],
        }),
        judgeProfiles: [],
        sandboxProfiles: [sandbox],
      },
    });
    expect(wrapper.find("#setting-judge-profile").exists()).toBe(false);
    expect(wrapper.text()).toContain("python:3.11-slim");
    await wrapper.find("input[type=checkbox]").setValue(true);
    await wrapper.find("form").trigger("submit");
    expect(wrapper.find("[role=alert]").text()).toContain("需要沙箱服务");
    await wrapper.find("#setting-sandbox-profile").setValue("s1");
    await wrapper.find("form").trigger("submit");
    expect(wrapper.emitted("save")![0]![0]).toMatchObject({ enabled: true, sandbox_profile_id: "s1" });

    await wrapper.find("#setting-sandbox-profile").setValue("");
    await wrapper.find("input[type=checkbox]").setValue(false);
    await wrapper.find("form").trigger("submit");
    expect(wrapper.emitted("save")![1]![0]).toMatchObject({ enabled: false, clear_sandbox_profile: true });
  });

  it("refuses to enable snapshot-incompatible benchmarks", async () => {
    const wrapper = mount(BenchmarkSettingsPanel, {
      props: {
        detail: detail({
          name: "scicode",
          requirements: { scoring_policy: "rule_default", judge_required: false, has_judge_definition: false, snapshot_compatible: false, limitation: "运行时下载 h5 文件" },
        }),
        judgeProfiles: [],
        sandboxProfiles: [],
      },
    });
    expect(wrapper.find("input[type=checkbox]").attributes("disabled")).toBeDefined();
    expect(wrapper.text()).toContain("运行时下载 h5 文件");
  });

  it("lets the user pick subsets and clears the setting when back to default", async () => {
    const wrapper = mount(BenchmarkSettingsPanel, {
      props: {
        detail: detail({
          name: "live_code_bench",
          requirements: { scoring_policy: "rule_default", judge_required: false, has_judge_definition: false, sandbox_mode: "optional" },
          subset_list: ["release_latest", "v5", "v6"],
          default_subsets: ["v6"],
          effective_subsets: ["v6"],
          can_enable: true,
          enable_blockers: [],
        }),
        judgeProfiles: [],
        sandboxProfiles: [],
      },
    });
    const boxes = wrapper.findAll(".subset-grid input[type=checkbox]");
    expect(boxes.map((box) => (box.element as HTMLInputElement).checked)).toEqual([false, false, true]);
    expect(wrapper.text()).toContain("默认只取 v6");
    await boxes[1]!.setValue(true);
    await wrapper.find("form").trigger("submit");
    expect(wrapper.emitted("save")![0]![0]).toMatchObject({ subset_list: ["v5", "v6"] });

    await boxes[1]!.setValue(false);
    await wrapper.find("form").trigger("submit");
    expect(wrapper.emitted("save")![1]![0]).toMatchObject({ clear_subset_list: true });

    await boxes[2]!.setValue(false);
    await wrapper.find("form").trigger("submit");
    expect(wrapper.find("[role=alert]").text()).toContain("至少要选择一个 subset");
  });

  it("renders extra params from spec with saved values", async () => {
    const wrapper = mount(BenchmarkSettingsPanel, {
      props: {
        detail: detail({
          name: "health_bench",
          requirements: { scoring_policy: "judge_only" },
          settings: {
            enabled: true,
            judge_profile: { id: "j1", name: "默认裁判" },
            judge_policy: null,
            sandbox_profile: null,
            extra_params: { version: "Hard" },
            subset_list: null,
            notes: "备注",
            updated_at: null,
          },
          extra_params_spec: { version: SPEC.version },
        }),
        judgeProfiles: [judge],
        sandboxProfiles: [],
      },
    });
    expect((wrapper.find("#setting-extra-version").element as HTMLSelectElement).value).toBe("Hard");
    expect((wrapper.find("#setting-judge-profile").element as HTMLSelectElement).value).toBe("j1");
    await wrapper.find("form").trigger("submit");
    expect(wrapper.emitted("save")![0]![0]).toMatchObject({ enabled: true, judge_profile_id: "j1", extra_params: { version: "Hard" }, notes: "备注" });
  });
});

describe("selected dataset helpers", () => {
  const dataset: DatasetSummary = {
    id: "d1",
    benchmark_name: "simple_qa",
    pretty_name: "SimpleQA",
    description: "",
    tags: [],
    source_dataset_id: "evalscope/SimpleQA",
    dataset_hub: "modelscope",
    eval_split: "test",
    metric_list: ["is_correct"],
    primary_metric: "is_correct",
    category: "llm",
    status: "ready",
    sample_count: 4326,
    total_size_bytes: null,
    imported_at: null,
    latest_import: null,
    evaluation_enabled: true,
    created_at: "2026-09-18T00:00:00Z",
    updated_at: "2026-09-18T00:00:00Z",
  };

  it("decides when a judge is used and what is missing", () => {
    const judgeOnly = item({});
    const ruleDefault = item({ name: "aime26", requirements: { scoring_policy: "rule_default", judge_required: false } });
    expect(usesJudge(judgeOnly, null)).toBe(true);
    expect(usesJudge(ruleDefault, null)).toBe(false);
    expect(usesJudge(ruleDefault, { strategy: "llm", repeats: 1, position_swap: "auto", aggregation: "mean", min_valid_judges: 1 })).toBe(true);
    expect(usesJudge(undefined, null)).toBe(false);
    const selection = { dataset, overrides: emptyOverrides(), judge_profile_id: null, judge_policy: null, sandbox_profile_id: null };
    expect(missingRequirement(selection, judgeOnly)).toContain("需要裁判模型");
    expect(missingRequirement({ ...selection, judge_profile_id: "j1" }, judgeOnly)).toBeNull();
    const sandboxRequired = item({ name: "mbpp", requirements: { scoring_policy: "rule_default", judge_required: false, has_judge_definition: false, sandbox_mode: "required" } });
    expect(missingRequirement(selection, sandboxRequired)).toContain("需要沙箱服务");
  });

  it("shows judge and sandbox selectors in the selected list", async () => {
    const selection = { dataset, overrides: emptyOverrides(), judge_profile_id: "j1", judge_policy: null, sandbox_profile_id: null };
    const wrapper = mount(SelectedDatasetList, {
      props: { modelValue: [selection], benchmarks: { simple_qa: item({}) }, judgeProfiles: [judge], sandboxProfiles: [sandbox] },
    });
    expect(wrapper.text()).toContain("裁判 默认裁判");
    expect(wrapper.find("#sandbox-0-profile").exists()).toBe(false);
    await wrapper.find("#judge-0-profile").setValue("");
    expect(wrapper.emitted("update:modelValue")![0]![0]).toMatchObject([{ judge_profile_id: null }]);
    await wrapper.find("#judge-0-repeats").setValue("3");
    expect(wrapper.emitted("update:modelValue")![1]![0]).toMatchObject([{ judge_policy: { strategy: "auto", repeats: 3 } }]);
  });

  it("parses JSON object text", () => {
    expect(parseJsonObject("")).toEqual({ value: {}, error: null });
    expect(parseJsonObject('{"a": 1}')).toEqual({ value: { a: 1 }, error: null });
    expect(parseJsonObject("[1]").error).toBe("请填写 JSON 对象");
    expect(parseJsonObject("{").error).toBe("JSON 格式无效");
  });
});

from evalscripts.catalog_export import export_catalog


def test_export_catalog_covers_all_categories() -> None:
    catalog = export_catalog()
    assert catalog["evalscope_version"] == "1.11.0"
    entries = {entry["name"]: entry for entry in catalog["benchmarks"]}
    assert len(entries) == 221
    # llm / vlm / agent 三类都在目录里，category 字段区分
    assert entries["aime26"]["category"] == "llm"
    assert entries["mmmu"]["category"] == "vlm"
    assert entries["gaia"]["category"] == "agent"
    # 快照方式装不下、不纳入目录的 benchmark 已排除，swe 系列保留并标记原因
    assert (
        "scicode" not in entries
        and "general_qa" not in entries
        and "general_t2i" not in entries
        and "needle_haystack" not in entries
        and "automation_bench" not in entries
        and "tau3_bench" not in entries
        and "terminal_bench_v2" not in entries
        and "deep_swe" not in entries
    )
    # aigc 类整类排除（4 个共享 T2V-Eval-Prompts 仓库无法引入，剩下的 gedit 单独存在显得孤立）
    assert all(entry["category"] != "aigc" for entry in entries.values())
    assert "gedit" not in entries and "evalmuse" not in entries
    assert entries["swe_bench_verified"]["snapshot_compatible"] is False
    assert entries["swe_bench_verified"]["limitation"]
    # dataset_id 为 GitHub URL 或裸名、文件命名不符的 benchmark 保留但标记不支持快照引入
    for name in ("general_fc", "kimi_verifier", "tau_bench", "toolathlon", "miniwob"):
        assert entries[name]["snapshot_compatible"] is False
        assert entries[name]["limitation"]
    # LiveCodeBench 的 subset 互相重叠，默认只取 v6；其它 benchmark 默认全部
    assert entries["live_code_bench"]["default_subsets"] == ["v6"]
    assert "v6" in entries["live_code_bench"]["subset_list"]
    assert entries["mmlu"]["default_subsets"] == []

    aime = entries["aime26"]
    assert aime["dataset_id"] == "evalscope/aime26"
    assert aime["category"] == "llm"
    assert aime["eval_split"] == "test"
    assert aime["scoring_policy"] == "rule_default"
    assert aime["has_judge_definition"] is True
    assert aime["sandbox_mode"] == "none"
    assert aime["snapshot_compatible"] is True
    assert aime["sample_count"] == 30
    assert aime["readme_zh"]

    simple_qa = entries["simple_qa"]
    assert simple_qa["scoring_policy"] == "judge_only"
    assert simple_qa["judge_required"] is True

    minerva = entries["minerva_math"]
    assert minerva["scoring_policy"] == "judge_default"
    assert minerva["judge_required"] is False and minerva["judge_by_default"] is True

    humaneval = entries["humaneval"]
    assert humaneval["sandbox_mode"] == "optional"
    assert humaneval["sandbox_config"]["image"] == "python:3.11-slim"
    assert humaneval["review_timeout"] == 4
    assert humaneval["aggregation"] == "mean_and_pass_at_k"
    assert entries["mbpp"]["sandbox_mode"] == "required"

    ifeval = entries["ifeval"]
    assert "langdetect" in ifeval["pip_requirements"]
    assert ifeval["nltk_resources"] == ["punkt_tab"]
    assert "averaged_perceptron_tagger_eng" in entries["ifbench"]["nltk_resources"]
    assert entries["ifbench"]["import_modules"] == ["emoji", "nltk", "syllapy"]
    assert "seqeval" in entries["conll2003"]["import_modules"]

    assert entries["mmlu"]["few_shot_num"] == 5
    assert entries["mmlu"]["train_split"] == "dev"
    assert len(entries["mmlu"]["subset_list"]) == 57
    assert entries["amc"]["split_as_subset"] is True
    assert entries["mmlu_pro"]["reformat_subset"] is True
    assert entries["live_code_bench"]["extra_params"]["start_date"]["type"]
    assert entries["truthful_qa"]["extra_params"]["multiple_correct"]["value"] is False
    assert entries["arena_hard"]["supports_position_swap"] is True
    assert entries["truthful_qa"]["evaluation_version"] == "v1.1"

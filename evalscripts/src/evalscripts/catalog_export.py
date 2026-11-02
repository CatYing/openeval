import argparse
import copy
import inspect
import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

# 有本地回退实现、沙箱可选的代码类 benchmark
SANDBOX_OPTIONAL = {"humaneval", "humaneval_plus", "live_code_bench"}

# subset 之间互相重叠、默认只取其中一部分的 benchmark；未列出的默认使用全部 subset
DEFAULT_SUBSETS: dict[str, list[str]] = {"live_code_bench": ["v6"]}

# evalscope 的 Tag 枚举值对应的中文标签
TAG_LABELS: dict[str, str] = {
    "Knowledge": "知识",
    "MCQ": "选择题",
    "Math": "数学",
    "Reasoning": "推理",
    "Coding": "代码",
    "Chinese": "中文",
    "Commonsense": "常识",
    "QA": "问答",
    "NER": "命名实体识别",
    "ReadingComprehension": "阅读理解",
    "Custom": "自定义",
    "InstructionFollowing": "指令遵循",
    "Arena": "对战",
    "LongContext": "长上下文",
    "Retrieval": "检索",
    "FunctionCalling": "函数调用",
    "TextToImage": "文生图",
    "TextToSpeech": "语音合成",
    "ImageEditing": "图像编辑",
    "MultiModal": "多模态",
    "MultiLingual": "多语言",
    "MultiTurn": "多轮对话",
    "Yes/No": "是非判断",
    "Hallucination": "幻觉",
    "Medical": "医疗",
    "Agent": "智能体",
    "MachineTranslation": "机器翻译",
    "Grounding": "视觉定位",
    "SpeechRecognition": "语音识别",
    "Audio": "音频",
    "ImageCaptioning": "图像描述",
    "Video": "视频",
}


def chinese_description(readme_zh: str, fallback: str) -> str:
    # 用 evalscope 自带的中文说明作简介：去掉开头的一级标题，其余正文保留；没有中文说明时用英文原文
    text = (readme_zh or "").strip()
    if not text:
        return (fallback or "").strip()
    lines = text.splitlines()
    if lines and lines[0].startswith("# "):
        lines = lines[1:]
    return "\n".join(lines).strip()


# 无法用「下载快照 + local_path」方式引入、但保留在目录里展示原因的 benchmark
KNOWN_LIMITATIONS: dict[str, str] = {
    "swe_bench_verified": "需要第二个 oracle 数据集与逐样本 Docker 镜像",
    "swe_bench_lite": "需要第二个 oracle 数据集与逐样本 Docker 镜像",
    "swe_bench_verified_mini": "需要第二个 oracle 数据集与逐样本 Docker 镜像",
    "general_fc": "数据仓库仅含 test.jsonl，与加载器要求的 {subset}_{split} 命名不符",
    "skillsbench": "任务从本地 tasks_dir 加载，未提供 ModelScope 数据集仓库",
    "kimi_verifier": "样本在运行时合成，dataset_id 仅为占位符",
    "bfcl_v4": "dataset_id 指向 GitHub 仓库，无法从 ModelScope 快照引入",
    "miniwob": "dataset_id 指向 GitHub 仓库，无法从 ModelScope 快照引入",
    "tau_bench": "dataset_id 指向 GitHub 仓库，无法从 ModelScope 快照引入",
    "toolathlon": "dataset_id 指向 GitHub 仓库，无法从 ModelScope 快照引入",
}

# 同样无法用快照方式引入、且不纳入平台目录的 benchmark，导出时直接跳过
EXCLUDED_BENCHMARKS: dict[str, str] = {
    "general_arena": "不读取数据集，而是读取已有评测报告目录构造对战数据",
    "data_collection": "dataset_id 为空，需要用户提供 collection schema 文件",
    "scicode": "运行时从固定地址下载 test_data.h5 到包目录，并需要本地构建 Docker 镜像",
    "aa_lcr": "需要额外下载 zip 文档包到本地缓存目录",
    "needle_haystack": "样本在运行时合成，并需要下载 tokenizer 模型",
    "seed_tts_eval": "被测模型须为 TTS 服务，评分依赖外部 ASR 接口",
    "general_qa": "用户自定义数据集入口，要求本地目录与固定文件命名",
    "general_mcq": "用户自定义数据集入口，要求本地目录与固定文件命名",
    "general_t2i": "用户自定义数据集入口，dataset_id 为占位符",
    "general_vmcq": "用户自定义数据集入口，dataset_id 为占位符",
    "general_vqa": "用户自定义数据集入口，dataset_id 为占位符",
    "perspective_gap_prompt_writing": "强制使用本地文件加载器",
    "perspective_gap_role_assignment": "强制使用本地文件加载器",
    "refcoco": "包含图片数据，评分依赖 pycocoevalcap 与 Java",
    "wmt24pp": "评分需要下载 COMET 与 XLM-RoBERTa 模型权重",
    "drivel_writing": "评分需要下载 roberta-large 模型权重",
    "automation_bench": "运行环境要求 Python 3.13+，当前 runner 镜像为 Python 3.11",
    "tau3_bench": "运行环境要求 Python 3.12-3.13，且其 tau2 依赖与 tau2_bench（v0.2.0）版本冲突",
    "terminal_bench_v2": "依赖 harbor 仅提供 Python 3.12+ 的版本，当前 runner 镜像为 Python 3.11",
    "terminal_bench_v2_1": "依赖 harbor 仅提供 Python 3.12+ 的版本，当前 runner 镜像为 Python 3.11",
    "deep_swe": "依赖 datacurve-pier 仅提供 Python 3.12+ 的版本，当前 runner 镜像为 Python 3.11",
}

# 整类排除的评测对象：AIGC 的 5 个 benchmark 里 4 个共享 T2V-Eval-Prompts 仓库无法快照引入，
# 剩下的 gedit 单独引入会让评测对象筛选里出现孤零零的 AIGC 选项，因此整类不纳入目录
EXCLUDED_CATEGORIES = {"aigc"}

LOADER_METHODS = ("load", "load_subset", "load_from_disk", "load_from_remote")
NLTK_PATTERN = re.compile(r"check_nltk_data\(\s*['\"]([A-Za-z0-9_]+)['\"]")
IMPORT_PATTERN = re.compile(r"check_import\(\s*(?:module_name\s*=\s*)?(\[[^\]]*\]|['\"][A-Za-z0-9_.]+['\"])")
STRING_PATTERN = re.compile(r"['\"]([A-Za-z0-9_.]+)['\"]")


def _benchmark_dir(adapter_cls: type, benchmarks_root: Path) -> Path:
    path = Path(inspect.getfile(adapter_cls)).resolve().parent
    while path != benchmarks_root and path.parent != benchmarks_root:
        path = path.parent
    return path


def _pip_requirements(benchmark_dir: Path) -> list[str]:
    requirements = benchmark_dir / "requirements.txt"
    if not requirements.is_file():
        return []
    return [
        line.strip()
        for line in requirements.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


def _nltk_resources(benchmark_dir: Path) -> list[str]:
    resources: set[str] = set()
    for path in benchmark_dir.rglob("*.py"):
        resources.update(NLTK_PATTERN.findall(path.read_text(encoding="utf-8")))
    return sorted(resources)


def _import_modules(benchmark_dir: Path, adapter_cls: type, stop_classes: tuple[type, ...]) -> list[str]:
    # benchmark 目录以及 adapter 继承链（到 DefaultDataAdapter 为止）源码里 check_import 检查的 Python 模块
    files = {path for path in benchmark_dir.rglob("*.py")}
    for klass in adapter_cls.__mro__:
        if klass in stop_classes:
            break
        source = inspect.getsourcefile(klass)
        if source:
            files.add(Path(source))
    modules: set[str] = set()
    for path in files:
        for group in IMPORT_PATTERN.findall(path.read_text(encoding="utf-8")):
            modules.update(STRING_PATTERN.findall(group))
    return sorted(modules)


def _overridden_methods(adapter_cls: type, stop_classes: tuple[type, ...], names: tuple[str, ...]) -> list[str]:
    found: list[str] = []
    for klass in adapter_cls.__mro__:
        if klass in stop_classes:
            break
        for name in names:
            if name in klass.__dict__ and name not in found:
                found.append(name)
    return found


def _serialize(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump()
    if isinstance(value, dict):
        return {key: _serialize(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_serialize(item) for item in value]
    return value


def export_catalog() -> dict[str, Any]:
    # evalscope 用 BUILD_DOC 标记表示只读取元信息，adapter 构造时缺少可选依赖不会报错
    os.environ["BUILD_DOC"] = "1"
    import evalscope  # noqa: F401  # 触发 benchmark 注册
    from evalscope.api.benchmark.adapters.default_data_adapter import DefaultDataAdapter
    from evalscope.api.mixin.llm_judge_mixin import LLMJudgeMixin
    from evalscope.api.registry import BENCHMARK_REGISTRY, get_benchmark
    from evalscope.constants import ScoringPolicy
    from evalscope.utils.doc_utils.generate_dataset_md import get_category_from_adapter_class
    from evalscope.utils.resource_utils import load_benchmark_data
    from evalscope.version import __version__

    benchmarks_root = Path(inspect.getfile(evalscope)).resolve().parent / "benchmarks"
    entries: list[dict[str, Any]] = []
    for name in sorted(BENCHMARK_REGISTRY.keys()):
        meta = BENCHMARK_REGISTRY[name]
        adapter_cls = meta.data_adapter
        category = get_category_from_adapter_class(adapter_cls)
        # llm / vlm / agent 纳入目录，用 category 字段区分；EXCLUDED_CATEGORIES 里的整类跳过
        if name in EXCLUDED_BENCHMARKS or category in EXCLUDED_CATEGORIES:
            continue
        adapter = get_benchmark(name)
        benchmark_dir = _benchmark_dir(adapter_cls, benchmarks_root)
        meta_data = load_benchmark_data(name).get(name, {})
        statistics = meta_data.get("statistics") or {}
        readme = meta_data.get("readme") or {}
        scoring_policy = ScoringPolicy(adapter.scoring_policy)
        sandbox_config = copy.deepcopy(meta.sandbox_config) or {}
        if name in KNOWN_LIMITATIONS:
            snapshot_compatible = False
            limitation = KNOWN_LIMITATIONS[name]
        else:
            snapshot_compatible = True
            limitation = None
        if not sandbox_config:
            sandbox_mode = "none"
        elif name in SANDBOX_OPTIONAL:
            sandbox_mode = "optional"
        else:
            sandbox_mode = "required"
        primary_metric = meta.primary_metric
        entries.append(
            {
                "name": name,
                "pretty_name": meta.pretty_name or name,
                "category": category,
                "description": chinese_description(readme.get("zh", ""), meta.description or ""),
                "tags": [TAG_LABELS.get(str(tag), str(tag)) for tag in meta.tags],
                "dataset_id": meta.dataset_id,
                "subset_list": list(meta.subset_list),
                "default_subsets": list(DEFAULT_SUBSETS.get(name, [])),
                "default_subset": meta.default_subset,
                "eval_split": meta.eval_split,
                "train_split": meta.train_split,
                "few_shot_num": meta.few_shot_num,
                "prompt_template": meta.prompt_template,
                "system_prompt": meta.system_prompt,
                "few_shot_prompt_template": meta.few_shot_prompt_template,
                "metric_list": _serialize(meta.metric_list),
                "primary_metric": _serialize(primary_metric) if not isinstance(primary_metric, str) else primary_metric,
                "aggregation": meta.aggregation,
                "evaluation_version": meta.evaluation_version,
                "review_timeout": meta.review_timeout,
                "shuffle_choices": meta.shuffle_choices,
                "extra_params": copy.deepcopy(meta.extra_params) or {},
                "sandbox_config": sandbox_config,
                "output_types": list(meta.output_types),
                "scoring_policy": scoring_policy.value,
                "judge_required": scoring_policy is ScoringPolicy.JUDGE_ONLY,
                "judge_by_default": scoring_policy.judge_by_default,
                "has_judge_definition": "judge_definition"
                in _overridden_methods(adapter_cls, (LLMJudgeMixin, DefaultDataAdapter), ("judge_definition",)),
                "supports_position_swap": bool(adapter.supports_position_swap),
                "split_as_subset": bool(adapter.split_as_subset),
                "reformat_subset": bool(adapter.reformat_subset),
                "custom_loader": _overridden_methods(adapter_cls, (DefaultDataAdapter,), LOADER_METHODS),
                "pip_requirements": _pip_requirements(benchmark_dir),
                "import_modules": _import_modules(benchmark_dir, adapter_cls, (DefaultDataAdapter,)),
                "nltk_resources": _nltk_resources(benchmark_dir),
                "sandbox_mode": sandbox_mode,
                "snapshot_compatible": snapshot_compatible,
                "limitation": limitation,
                "sample_count": statistics.get("total_samples"),
                "statistics": statistics or None,
                "sample_example": meta_data.get("sample_example"),
                "readme_zh": readme.get("zh", ""),
                "readme_en": readme.get("en", ""),
            }
        )
    return {
        "evalscope_version": __version__,
        "generated_at": datetime.now(UTC).isoformat(),
        "benchmarks": entries,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="导出 evalscope 的 benchmark 目录（llm / vlm / agent）")
    parser.add_argument("--output", required=True, help="输出 JSON 文件路径")
    args = parser.parse_args()
    catalog = export_catalog()
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"已导出 {len(catalog['benchmarks'])} 个 benchmark 到 {output}")

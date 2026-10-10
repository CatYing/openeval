import os
from pathlib import Path

from evalscripts.inspection import inspect_snapshot
from evalscripts.manifest import scan_snapshot

ARTIFACTS = Path(__file__).resolve().parent.parent / ".artifacts" / "test_inspection"


def test_inspect_aime26_snapshot() -> None:
    # 真实从 ModelScope 下载 aime26 快照（约 20 KB），再用 adapter 加载
    os.environ["MODELSCOPE_CACHE"] = str(ARTIFACTS / "modelscope")
    from evalscope.api.dataset import download_dataset_snapshot

    root = Path(
        download_dataset_snapshot("evalscope/aime26", data_source="modelscope", cache_dir=str(ARTIFACTS / "snapshot"))
    )
    files = scan_snapshot(root)
    assert any(item.path.endswith(".jsonl") for item in files)

    result = inspect_snapshot("aime26", root, ARTIFACTS / "cache", "test", ["default"])
    assert result["sample_count"] == 30
    assert result["split_counts"] == [{"split": "test", "sample_count": 30}]
    column_names = [column["name"] for column in result["columns"]]
    assert column_names[:4] == ["subset", "id", "input", "target"]
    assert len(result["sample_preview"]) == 20
    assert result["sample_preview"][0]["target"] == "277"
    assert "Patrick" in result["sample_preview"][0]["input"]
    assert all(len(str(value)) <= 560 for row in result["sample_preview"] for value in row.values())

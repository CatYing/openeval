import hashlib
import shutil
from pathlib import Path

import pytest

from evalscripts.manifest import build_manifest, content_sha256, scan_snapshot, sha256_file

ARTIFACTS = Path(__file__).resolve().parent.parent / ".artifacts" / "test_manifest"


@pytest.fixture
def snapshot_dir() -> Path:
    if ARTIFACTS.exists():
        shutil.rmtree(ARTIFACTS)
    (ARTIFACTS / "data").mkdir(parents=True)
    (ARTIFACTS / ".git").mkdir()
    (ARTIFACTS / "README.md").write_text("readme", encoding="utf-8")
    (ARTIFACTS / "data" / "test.jsonl").write_text('{"a": 1}\n{"a": 2}\n', encoding="utf-8")
    (ARTIFACTS / ".git" / "config").write_text("ignored", encoding="utf-8")
    return ARTIFACTS


def test_scan_snapshot_orders_and_hashes(snapshot_dir: Path) -> None:
    files = scan_snapshot(snapshot_dir)
    assert [item.path for item in files] == ["README.md", "data/test.jsonl"]
    assert files[0].sha256 == hashlib.sha256(b"readme").hexdigest()
    assert files[1].size_bytes == len('{"a": 1}\n{"a": 2}\n')
    assert sha256_file(snapshot_dir / "README.md") == files[0].sha256


def test_content_sha256_is_stable(snapshot_dir: Path) -> None:
    first = content_sha256(scan_snapshot(snapshot_dir))
    second = content_sha256(scan_snapshot(snapshot_dir))
    assert first == second
    (snapshot_dir / "README.md").write_text("changed", encoding="utf-8")
    assert content_sha256(scan_snapshot(snapshot_dir)) != first


def test_scan_snapshot_rejects_empty_directory() -> None:
    empty = ARTIFACTS.parent / "test_manifest_empty"
    if empty.exists():
        shutil.rmtree(empty)
    empty.mkdir(parents=True)
    with pytest.raises(FileNotFoundError):
        scan_snapshot(empty)


def test_build_manifest(snapshot_dir: Path) -> None:
    files = scan_snapshot(snapshot_dir)
    inspection = {"sample_count": 2, "split_counts": [], "columns": [], "sample_preview": []}
    manifest = build_manifest(
        "aime26", "evalscope/aime26", "modelscope", "test", "datasets/x/imports/y/", files, inspection, "1.11.0"
    )
    assert manifest["file_count"] == 2
    assert manifest["total_size_bytes"] == sum(item.size_bytes for item in files)
    assert manifest["snapshot_prefix"] == "datasets/x/imports/y/snapshot/"
    assert manifest["content_sha256"] == content_sha256(files)
    assert manifest["sample_count"] == 2
    assert manifest["files"][0]["path"] == "README.md"

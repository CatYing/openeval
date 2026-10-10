import hashlib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

SKIPPED_DIRECTORIES = {".git", "__pycache__"}


@dataclass(frozen=True)
class SnapshotFile:
    path: str
    size_bytes: int
    sha256: str


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def scan_snapshot(root: Path) -> list[SnapshotFile]:
    # 按相对路径排序，保证 content_sha256 稳定
    files: list[SnapshotFile] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(root)
        if any(part in SKIPPED_DIRECTORIES for part in relative.parts[:-1]):
            continue
        files.append(SnapshotFile(path=relative.as_posix(), size_bytes=path.stat().st_size, sha256=sha256_file(path)))
    if not files:
        raise FileNotFoundError(f"快照目录没有任何文件: {root}")
    return files


def content_sha256(files: list[SnapshotFile]) -> str:
    digest = hashlib.sha256()
    for item in files:
        digest.update(f"{item.path}\t{item.sha256}\n".encode())
    return digest.hexdigest()


def build_manifest(
    benchmark_name: str,
    source_dataset_id: str,
    dataset_hub: str,
    eval_split: str | None,
    storage_prefix: str,
    files: list[SnapshotFile],
    inspection: dict[str, Any],
    evalscope_version: str,
) -> dict[str, Any]:
    return {
        "benchmark_name": benchmark_name,
        "source": {"dataset_id": source_dataset_id, "dataset_hub": dataset_hub},
        "eval_split": eval_split,
        "storage_prefix": storage_prefix,
        "snapshot_prefix": f"{storage_prefix}snapshot/",
        "files": [asdict(item) for item in files],
        "file_count": len(files),
        "total_size_bytes": sum(item.size_bytes for item in files),
        "content_sha256": content_sha256(files),
        "evalscope_version": evalscope_version,
        **inspection,
    }

import json
import os
from pathlib import Path
from typing import Any

import boto3
from botocore.config import Config


class ObjectStore:
    def __init__(self, endpoint_url: str, access_key_id: str, secret_access_key: str, region: str, bucket: str) -> None:
        self.bucket = bucket
        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name=region,
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )

    @classmethod
    def from_environ(cls, bucket: str) -> "ObjectStore":
        return cls(
            endpoint_url=os.environ["S3_ENDPOINT_URL"],
            access_key_id=os.environ["S3_ACCESS_KEY_ID"],
            secret_access_key=os.environ["S3_SECRET_ACCESS_KEY"],
            region=os.environ["S3_REGION"],
            bucket=bucket,
        )

    def upload_file(self, local_path: Path, key: str) -> None:
        self.client.upload_file(str(local_path), self.bucket, key)

    def put_json(self, key: str, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.client.put_object(Bucket=self.bucket, Key=key, Body=body, ContentType="application/json")

    def upload_directory(self, local_dir: Path, prefix: str) -> list[tuple[str, int]]:
        # 上传目录下全部文件，返回 (key, size) 列表
        uploaded: list[tuple[str, int]] = []
        for path in sorted(local_dir.rglob("*")):
            if not path.is_file():
                continue
            key = f"{prefix}{path.relative_to(local_dir).as_posix()}"
            self.upload_file(path, key)
            uploaded.append((key, path.stat().st_size))
        return uploaded

    def list_keys(self, prefix: str) -> list[str]:
        keys: list[str] = []
        paginator = self.client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
            keys.extend(item["Key"] for item in page.get("Contents", []))
        return keys

    def download_prefix(self, prefix: str, local_dir: Path) -> list[Path]:
        # 把前缀下全部对象下载到本地目录，保持相对路径
        downloaded: list[Path] = []
        for key in self.list_keys(prefix):
            relative = key[len(prefix) :]
            if not relative:
                continue
            target = local_dir / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            self.client.download_file(self.bucket, key, str(target))
            downloaded.append(target)
        if not downloaded:
            raise FileNotFoundError(f"对象存储前缀下没有任何文件: {prefix}")
        return downloaded

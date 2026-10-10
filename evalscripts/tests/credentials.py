import re
from dataclasses import dataclass
from pathlib import Path

TO_TEST_PATH = Path(__file__).resolve().parent.parent.parent / "to_test"


@dataclass(frozen=True)
class ModelCredentials:
    base_url: str
    api_key: str
    model_id: str
    judge_model_id: str


def load_model_credentials() -> ModelCredentials:
    # 仓库根目录 to_test 文件：每行 "键: 值"，冒号可能是半角或全角
    values: dict[str, str] = {}
    for line in TO_TEST_PATH.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        key, value = re.split(r"[:：]", line, maxsplit=1)
        values[key.strip()] = value.strip()
    return ModelCredentials(
        base_url=values["Base_url"],
        api_key=values["Header"],
        model_id=values["被测模型"],
        judge_model_id=values["裁判模型"],
    )

"""golden 快照读写。只在显式 UPDATE_GOLDEN=1 时允许改写基线。"""
import json
import os
from pathlib import Path

GOLDEN = Path(__file__).parent / "golden"


def check_golden(name: str, got) -> None:
    path = GOLDEN / name
    text = json.dumps(got, ensure_ascii=False, sort_keys=True, indent=1)
    if os.environ.get("UPDATE_GOLDEN") == "1":
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return
    assert path.exists(), f"缺少基线 {name}，请先运行：UPDATE_GOLDEN=1 pytest"
    exp = json.loads(path.read_text(encoding="utf-8"))
    assert got == exp, f"golden 不一致：{name}"

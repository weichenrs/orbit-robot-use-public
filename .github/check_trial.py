"""Verify local-policy outcomes independently of trial.py's assertions."""
import json
import sys
from pathlib import Path

STOP = "抓空 · 已停止重试"
EXPECTED = {
    "red-once-0": ("未完成", STOP, 1, 1),
    "red-once-1": ("放置成功", "", 1, 2),
    "red-off-1": ("放置成功", "", 0, 1),
    "blue-once-1": ("放置成功", "", 1, 2),
    "gold-once-1": ("放置成功", "", 1, 2),
    "red-twice-1": ("未完成", STOP, 2, 2),
}


def verify(rows):
    remaining = EXPECTED.copy()
    for row in rows:
        name = row["case"]
        if name not in remaining:
            raise ValueError(f"Unexpected or repeated case: {name}")
        expected = remaining.pop(name)
        actual = tuple(row[k] for k in ("phase", "err", "misses", "attempts"))
        if actual != expected or any(type(n) is not int for n in actual[2:]):
            raise ValueError(f"{name}: expected {expected}, got {actual}")
    if remaining:
        raise ValueError(f"Missing cases: {sorted(remaining)}")


if __name__ == "__main__":
    verify(json.loads(Path(sys.argv[1]).read_text(encoding="utf8")))

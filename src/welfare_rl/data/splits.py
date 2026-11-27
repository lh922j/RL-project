"""결정적 train/val/test 분할. 같은 키는 항상 같은 분할에 들어간다."""

from __future__ import annotations

import hashlib

SPLITS = (("train", 70), ("val", 15), ("test", 15))


def split_of(key: str) -> str:
    bucket = int(hashlib.md5(key.encode()).hexdigest(), 16) % 100
    acc = 0
    for name, pct in SPLITS:
        acc += pct
        if bucket < acc:
            return name
    raise AssertionError("unreachable")

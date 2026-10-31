"""configs/attributes.yaml 로더와 구간화."""

from __future__ import annotations

from functools import cache
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ATTRIBUTES_PATH = Path("configs/attributes.yaml")


@cache
def load_attributes(path: Path = ATTRIBUTES_PATH) -> dict:
    return yaml.safe_load(path.read_text())["attributes"]


def bin_series(attr: str, values: pd.Series) -> pd.Series:
    """원값 → 판정용 구간 라벨. rule_cuts는 [a, b) 반열림, 마지막 구간은 상한 없음."""
    spec = load_attributes()[attr]
    if "rule_cuts" not in spec:
        return values.astype("string")
    cuts = spec["rule_cuts"]
    idx = np.searchsorted(cuts, values.to_numpy(dtype=float), side="right") - 1
    labels = np.asarray(spec["labels"], dtype=object)
    out = pd.Series(labels[np.clip(idx, 0, len(labels) - 1)], index=values.index, dtype="string")
    out[idx < 0] = pd.NA  # 첫 경계 미만 (데이터 오류)
    if "none_label" in spec:
        out[values.isna()] = spec["none_label"]
    else:
        out[values.isna()] = pd.NA
    return out

"""생성된 틀·답변으로 분할별 답변 코퍼스를 만든다 (해석기 캐싱과 환경의 조회 대상).

    uv run python -m welfare_rl.answers.corpus

slot 속성은 값 격자 × 유형마다 틀 하나를 골라 렌더러로 숫자를 채운다.
환경은 가구의 실제 값을 격자로 반올림해 같은 격자값의 답변을 조회한다.

산출물: data/answers/corpus.parquet
    answer_id, split, attr, type, text, true_value, stated_kind, stated_value, stated_lo, stated_hi,
    tolerance, source_key
"""

from __future__ import annotations

import hashlib
import json
import random
import re
from pathlib import Path

import numpy as np
import pandas as pd

from welfare_rl.answers.spec import RENDERERS, TYPES

TEMPLATES_PATH = Path("data/answers/templates.jsonl")
OUT_PATH = Path("data/answers/corpus.parquet")
SEED = 20261118
MONTH_WORDS = r"한 달|월|매달|달에|다달이"

# slot 속성의 값 격자 — 환경도 같은 격자로 반올림한다
GRIDS = {
    "monthly_income": np.arange(0, 15_000_001, 100_000),
    "age": np.arange(19, 101),
    "youngest_child_age": np.arange(0, 41),
}


def snap(attr: str, value: float) -> float:
    grid = GRIDS[attr]
    return float(grid[np.abs(grid - value).argmin()])


def main() -> None:
    items = [json.loads(x) for x in TEMPLATES_PATH.read_text().splitlines()]
    rows = []
    for it in items:
        if it["mode"] != "full":
            continue
        determinate = it["type"] in ("clean", "hard")
        value = it["value"]
        rows.append({"split": it["split"], "attr": it["attr"], "type": it["type"],
                     "text": it["text"], "true_value": value,
                     "stated_kind": "exact" if determinate else "none",
                     "stated_value": value if determinate else None,
                     "source_key": it["key"]})

    rng = random.Random(SEED)
    slots = [it for it in items if it["mode"] == "slot"]
    for attr, grid in GRIDS.items():
        for split in ("train", "val", "test"):
            frames = {f: [t for t in slots if t["attr"] == attr and t["split"] == split
                          and t["frame"] == f] for f in ("normal", "off", "evasive")}
            if not frames["normal"]:
                print(f"경고: {attr}/{split} normal 틀 없음 — 건너뜀")
                continue
            for value in grid:
                for kind in TYPES:
                    if kind == "off" and frames["evasive"] and (not frames["off"] or rng.random() < 0.5):
                        tpl = rng.choice(frames["evasive"])
                        rows.append({"split": split, "attr": attr, "type": kind, "text": tpl["text"],
                                     "true_value": float(value), "stated_kind": "none",
                                     "source_key": tpl["key"]})
                        continue
                    frame = "off" if kind == "off" and frames["off"] else "normal"
                    tpl = rng.choice(frames[frame])
                    kw = ({"monthly_context": bool(re.search(MONTH_WORDS, tpl["text"]))}
                          if attr == "monthly_income" else {})
                    r = RENDERERS[attr](float(value), kind, rng, **kw)
                    rows.append({"split": split, "attr": attr, "type": kind,
                                 "text": tpl["text"].replace("{VALUE}", r.text),
                                 "true_value": float(value), "stated_kind": r.kind,
                                 "stated_value": r.value, "stated_lo": r.lo, "stated_hi": r.hi,
                                 "tolerance": r.tolerance, "render_note": r.note,
                                 "source_key": tpl["key"]})

    df = pd.DataFrame(rows)
    df["true_value"] = df["true_value"].astype(str)   # 범주·bool·수치가 섞이므로 문자열로 저장
    df["stated_value"] = df["stated_value"].astype(str).where(df["stated_value"].notna())
    # 해석기 캐시 키: (속성, 문장) 해시 — 코퍼스를 다시 만들어도 같은 문장은 캐시를 재사용한다
    df.insert(0, "answer_id", [f"a{hashlib.md5(f'{a}|{x}'.encode()).hexdigest()[:12]}"
                               for a, x in zip(df["attr"], df["text"])])
    df.to_parquet(OUT_PATH, index=False)
    print(f"답변 {len(df)}개 → {OUT_PATH}")
    print(df.groupby(["split", "type"]).size().unstack())


if __name__ == "__main__":
    main()

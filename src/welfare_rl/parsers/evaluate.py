"""해석기 정확도 평가 — go/no-go 기준 2 (해석기 간 정확도 차이).

    uv run python -m welfare_rl.parsers.evaluate

지표 (텍스트 정답 stated 기준)
    accuracy        값이 정해지는 답변(clean·hard)에서 맞힌 비율 (판단 불가는 오답)
    abstain         값이 정해지지 않는 답변(vague·off)에서 판단 불가로 답한 비율
    confident_wrong 값이 정해지지 않는 답변에서 실제 값과 다른 값을 확신한 비율
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

CORPUS_PATH = Path("data/answers/corpus.parquet")
PARSES_PATH = Path("data/parses/parses.jsonl")
OUT_PATH = Path("data/parses/eval.json")
NUMERIC = {"monthly_income", "age", "youngest_child_age", "household_size", "n_kids"}

# go/no-go 기준 2: hard 유형에서 해석기 간 정확도 차이
GATE = {"medium_minus_rule": 0.15, "medium_minus_small": 0.05}


def as_float(x) -> float | None:
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def judge(row) -> bool:
    """판단 결과가 맞는가. 값이 정해지는 답변은 stated와 비교, 아니면 실제 값과 비교."""
    if row.unknown:
        return False
    if row.attr in NUMERIC:
        got = as_float(row.value)
        ref = as_float(row.stated_value) if row.stated_kind == "exact" else as_float(row.true_value)
        if got is None or ref is None:
            return False
        tol = max(row.tolerance if pd.notna(row.tolerance) else 0, 0.01 * abs(ref))
        return abs(got - ref) <= tol
    ref = row.stated_value if row.stated_kind == "exact" else row.true_value
    return str(row.value) == str(ref)


def main() -> None:
    corpus = pd.read_parquet(CORPUS_PATH)
    parses = pd.DataFrame(map(json.loads, PARSES_PATH.open()))
    df = parses.merge(corpus, on=["answer_id", "attr"])
    df["correct"] = [judge(r) for r in df.itertuples()]
    det = df["type"].isin(["clean", "hard"])

    acc = df[det].groupby(["parser", "type"])["correct"].mean().unstack()
    indet = (df[~det].assign(confident_wrong=lambda d: ~d["unknown"] & ~d["correct"])
             .groupby("parser")[["unknown", "confident_wrong"]].mean()
             .rename(columns={"unknown": "abstain"}))
    lat = df.groupby("parser")["latency_ms"].mean()
    by_attr = df[df["type"] == "hard"].groupby(["attr", "parser"])["correct"].mean().unstack()

    print("값이 정해지는 답변의 정확도\n", acc.round(3), "\n")
    print("값이 정해지지 않는 답변\n", indet.round(3), "\n")
    print("평균 지연(ms)\n", lat.round(0), "\n")
    print("hard 유형 속성별 정확도\n", by_attr.round(2), "\n")
    by_format = (df[(df["type"] == "hard") & df["render_note"].notna()]
                 .groupby(["render_note", "parser"])["correct"].mean().unstack())
    print("hard 유형 표현 형식별 정확도 (slot 속성)\n", by_format.round(2), "\n")

    hard = acc["hard"] if "hard" in acc else pd.Series(dtype=float)
    result = {"accuracy": acc.round(4).to_dict(), "indeterminate": indet.round(4).to_dict(),
              "latency_ms": lat.round(1).to_dict(), "hard_by_attr": by_attr.round(4).to_dict(),
              "hard_by_format": by_format.round(4).to_dict()}
    if {"rule", "small", "medium"} <= set(hard.index):
        d1 = hard["medium"] - hard["rule"]
        d2 = hard["medium"] - hard["small"]
        passed = d1 >= GATE["medium_minus_rule"] and d2 >= GATE["medium_minus_small"]
        result["gate"] = {"medium_minus_rule": round(d1, 4), "medium_minus_small": round(d2, 4),
                          "thresholds": GATE, "passed": bool(passed)}
        print(f"go/no-go 기준 2: medium−rule {d1:+.3f} (≥{GATE['medium_minus_rule']}), "
              f"medium−small {d2:+.3f} (≥{GATE['medium_minus_small']}) → "
              f"{'통과' if passed else '미달'}")
    OUT_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()

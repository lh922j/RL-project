"""답변 코퍼스를 해석기 3종(rule / small / medium)으로 해석해 캐싱한다. 재실행하면 이어서 한다.

    uv run python -m welfare_rl.parsers.run --parsers rule,small,medium [--limit N] [--splits val]

가드레일(시스템 fallback): LLM 출력이 JSON이 아니거나 값이 허용 범위 밖이면 그 출력을 버리고
"판단 불가"(value=None)로 기록한다. 이것은 RL이 학습하는 판단 fallback과 별개의 엔지니어링 층이다.

산출물: data/parses/parses.jsonl, data/parses/guardrail_report.jsonl
"""

from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path

import pandas as pd

from welfare_rl.answers.spec import FULL_VALUES, QUESTIONS
from welfare_rl.guardrails.core import GuardrailReport, load_config
from welfare_rl.parsers import rule

CORPUS_PATH = Path("data/answers/corpus.parquet")
OUT_PATH = Path("data/parses/parses.jsonl")
REPORT_PATH = Path("data/parses/guardrail_report.jsonl")

ROLE = {"small": "parser_small", "medium": "parser_medium"}
NUMERIC = {
    "monthly_income": ("가구 전체의 한 달 소득(원 단위 정수). 연봉으로 말하면 12로 나눈다", 0, 100_000_000),
    "age": ("답한 사람 본인의 만 나이(년, 정수). 출생연도로 말하면 2026에서 뺀다", 0, 120),
    "youngest_child_age": ("막내 자녀의 만 나이(년, 정수). 개월로 말하면 12로 나눠 내림한다", 0, 100),
    "household_size": ("본인 포함 함께 사는 가구원 수(정수)", 1, 20),
    "n_kids": ("함께 사는 자녀(손자녀 포함) 수(정수)", 0, 15),
}
SYSTEM = ("너는 복지 상담 기록에서 정보를 추출하는 도구다. 상담원 질문과 시민 답변을 보고 요청한 항목의 값을 "
          "JSON 한 줄로만 출력한다. 답변만으로 값을 하나로 확정할 수 없으면 \"unknown\": true 로 한다. "
          "오늘은 2026년이다.")


def domain(attr: str) -> list | None:
    if attr in NUMERIC:
        return None
    return list(FULL_VALUES[attr])


def user_prompt(attr: str, text: str) -> str:
    if attr in NUMERIC:
        desc = NUMERIC[attr][0]
        fmt = '{"value": 정수 또는 null, "unknown": true 또는 false}'
    else:
        vals = domain(attr)
        desc = f"{attr} ({' / '.join(map(str, vals))})"
        shown = " 또는 ".join(json.dumps(v, ensure_ascii=False) for v in vals)
        fmt = f'{{"value": {shown} 또는 null, "unknown": true 또는 false}}'
    return f"[질문] {QUESTIONS[attr]}\n[답변] {text}\n[추출 항목] {desc}\n[출력 형식] {fmt}\nJSON:"


def validate(attr: str, raw: str, report: GuardrailReport, target: str):
    """LLM 출력 → (value, unknown, valid). 가드레일 위반은 판단 불가로 떨어뜨린다."""
    m = re.search(r"\{.*?\}", raw, re.DOTALL)
    try:
        obj = json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        obj = None
    if not isinstance(obj, dict) or "value" not in obj:
        report.add("json_valid", target, f"JSON 아님: {raw[:50]}")
        return None, True, False
    value, unknown = obj.get("value"), bool(obj.get("unknown", False))
    if unknown and value is not None:
        report.add("unknown_with_value", target, f"unknown인데 값 {value}")
    if unknown or value is None:
        return None, True, True
    if attr in NUMERIC:
        _, lo, hi = NUMERIC[attr]
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not lo <= value <= hi:
            report.add("value_in_domain", target, f"{attr}={value!r} 범위 밖")
            return None, True, False
    elif value not in domain(attr):
        report.add("value_in_domain", target, f"{attr}={value!r} 허용 값 아님")
        return None, True, False
    return value, False, True


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--parsers", default="rule,small,medium")
    ap.add_argument("--splits", default="train,val,test")
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()

    report = GuardrailReport("parses", load_config()["parses"])
    corpus = pd.read_parquet(CORPUS_PATH)
    corpus = corpus[corpus["split"].isin(args.splits.split(","))]
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if OUT_PATH.exists():
        done = {(r["answer_id"], r["parser"]) for r in map(json.loads, OUT_PATH.open())}

    with OUT_PATH.open("a") as f:
        for parser in args.parsers.split(","):
            todo = corpus[[(a, parser) not in done for a in corpus["answer_id"]]]
            todo = todo.drop_duplicates("answer_id")  # 같은 문장은 한 번만 해석
            if args.limit:
                todo = todo.head(args.limit)
            print(f"[{parser}] {len(todo)}개")
            if parser != "rule":
                from welfare_rl import llm
            for i, row in enumerate(todo.itertuples()):
                target = f"{row.answer_id}/{parser}"
                if parser == "rule":
                    p = rule.parse(row.attr, row.text)
                    rec = {"value": p.value, "unknown": p.value is None,
                           "confidence": p.confidence, "valid": True, "latency_ms": 0.0, "raw": ""}
                else:
                    comp = llm.complete(ROLE[parser], SYSTEM, user_prompt(row.attr, row.text),
                                        max_tokens=40)
                    value, unknown, valid = validate(row.attr, comp.text, report, target)
                    rec = {"value": value, "unknown": unknown,
                           "confidence": math.exp(comp.min_logprob) if valid else 0.0,
                           "valid": valid, "latency_ms": round(comp.latency_ms, 1),
                           "prompt_tokens": comp.prompt_tokens,
                           "generation_tokens": comp.generation_tokens, "raw": comp.text}
                f.write(json.dumps({"answer_id": row.answer_id, "parser": parser, "attr": row.attr,
                                    **rec}, ensure_ascii=False, default=str) + "\n")
                f.flush()
                if parser != "rule" and (i + 1) % 100 == 0:
                    print(f"  {i + 1}/{len(todo)}  최근 지연 {rec['latency_ms']:.0f}ms")

    report.write(REPORT_PATH)
    print(report.summary())


if __name__ == "__main__":
    main()

"""생성 모델(Gemma 4 E4B)로 답변 틀·답변을 만든다. 중단 후 재실행하면 이어서 생성한다.

    uv run python -m welfare_rl.answers.generate [--limit N] [--attrs a,b]

산출물
    data/answers/raw.jsonl          모든 시도 (accepted 여부 포함)
    data/answers/templates.jsonl    가드레일을 통과한 항목
    data/answers/guardrail_report.jsonl
게이트: 칸(속성×값/틀×유형)별 통과 개수가 목표 × min_cell_yield 미만이면 종료 코드 1.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

from welfare_rl.answers.spec import (
    FULL_VALUES,
    QUESTIONS,
    SLOT_ATTRS,
    SLOT_FRAMES,
    TYPE_GUIDE,
    TYPES,
)
from welfare_rl.data.splits import split_of
from welfare_rl.guardrails.core import GuardrailReport, load_config

OUT_DIR = Path("data/answers")
RAW_PATH = OUT_DIR / "raw.jsonl"
OUT_PATH = OUT_DIR / "templates.jsonl"
REPORT_PATH = OUT_DIR / "guardrail_report.jsonl"
POOL_PATH = Path("data/households/pool.parquet")

K_FULL = 6                                    # (속성, 값, 유형)당 답변 수
K_SLOT = {"normal": 24, "off": 8, "evasive": 8}
MAX_TRIES = 3
SLOT_UNIT_EXAMPLE = {"monthly_income": "\"230만 원\"", "age": "\"45살\"",
                     "youngest_child_age": "\"7살\""}

SYSTEM = ("너는 복지 상담을 받는 한국인 시민 역할을 한다. 주어진 인물의 말투와 상황에 맞게 "
          "상담원 질문에 대한 답변을 한두 문장으로만 쓴다. 따옴표, 설명, 머리말 없이 답변만 출력한다.")


def jobs() -> list[dict]:
    out = []
    for attr, values in FULL_VALUES.items():
        for value, desc in values.items():
            for kind in TYPES:
                for k in range(K_FULL):
                    out.append({"key": f"full|{attr}|{value}|{kind}|{k}", "mode": "full",
                                "attr": attr, "value": value, "desc": desc, "type": kind})
    for attr in SLOT_ATTRS:
        for frame, n in K_SLOT.items():
            for k in range(n):
                out.append({"key": f"slot|{attr}|{frame}|{k}", "mode": "slot", "attr": attr,
                            "frame": frame})
    for j in out:
        j["split"] = split_of(j["key"])
    return out


def prompt(job: dict, persona: str) -> str:
    head = f"[인물] {persona}\n[상담원 질문] {QUESTIONS[job['attr']]}\n"
    if job["mode"] == "full":
        return (head + f"[답변에 담을 사실] {job['desc']}\n"
                f"[답변 방식] {TYPE_GUIDE[job['type']]}\n답변:")
    if job["frame"] == "evasive":
        return head + "[답변 방식] 대답을 꺼리거나 얼버무린다. 숫자는 쓰지 않는다.\n답변:"
    return (head + f"[답변 방식] {SLOT_FRAMES[job['attr']][job['frame']]}. 인물의 처지나 감정이 "
            "드러나게 쓴다. 값이 들어갈 자리는 {VALUE} 로 정확히 한 번만 쓴다. {VALUE}에는 단위까지 "
            f"들어가므로(예: {SLOT_UNIT_EXAMPLE[job['attr']]}) 뒤에 단위를 붙이지 않고, 다른 숫자는 쓰지 "
            "않는다.\n답변:")


def clean_output(text: str) -> str:
    text = text.strip().splitlines()[0] if text.strip() else ""
    text = re.sub(r"^(답변|시민)\s*[:：]\s*", "", text)
    return text.strip().strip('"“”\'')


UNIT_AFTER_SLOT = r"\{VALUE\}\s*(만\s*원|원|만|살|세|개월|년생)"


def repair(job: dict, text: str, report: GuardrailReport) -> str:
    """결정적으로 고칠 수 있는 오류는 버리지 않고 수리한다. 수리 사실은 soft로 기록."""
    if job["mode"] == "slot" and re.search(UNIT_AFTER_SLOT, text):
        report.add("unit_repaired", job["key"], f"단위 제거: {text[:40]}")
        text = re.sub(UNIT_AFTER_SLOT, "{VALUE}", text)
    return text


def check_item(job: dict, text: str, report: GuardrailReport) -> bool:
    """항목 가드레일. hard 위반이면 False (버림)."""
    key = job["key"]
    before = len(report.findings)
    n_slot = text.count("{VALUE}")
    expected = 1 if job["mode"] == "slot" and job["frame"] != "evasive" else 0
    if n_slot != expected:
        report.add("placeholder_count", key, f"{{VALUE}} {n_slot}개 (기대 {expected})")
    if job["mode"] == "slot" and re.search(r"\d", text.replace("{VALUE}", "")):
        report.add("no_extra_digits", key, f"틀에 숫자: {text[:40]}")
    if re.search(UNIT_AFTER_SLOT, text):
        report.add("unit_after_slot", key, f"{{VALUE}} 뒤에 단위 중복: {text[:40]}")
    if not 4 <= len(text) <= 150:
        report.add("length_bounds", key, f"길이 {len(text)}")
    letters = re.findall(r"[가-힣A-Za-z]", text.replace("{VALUE}", ""))  # 자리표시자 제외
    if letters and sum(c >= "가" for c in letters) / len(letters) < 0.6:
        report.add("hangul_ratio", key, f"한글 비율 낮음: {text[:40]}")
    new = report.findings[before:]
    return not any(f.mode == "hard" for f in new)


def main() -> None:
    from welfare_rl import llm  # 모델 로딩이 무거우므로 실행 시점에 import

    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, help="이번 실행에서 처리할 최대 작업 수")
    ap.add_argument("--attrs", help="쉼표로 구분한 속성만")
    args = ap.parse_args()

    config = load_config()
    scratch = GuardrailReport("answers", config["answers"])  # 생성 중 재시도 판단용
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    raw = [json.loads(x) for x in RAW_PATH.read_text().splitlines()] if RAW_PATH.exists() else []
    done = {r["key"] for r in raw if check_item(r, repair(r, r["text"], scratch), scratch)}
    tries = Counter(r["key"] for r in raw)

    pool = pd.read_parquet(POOL_PATH, columns=["uuid", "persona"])
    pool["split"] = pool["uuid"].map(split_of)
    personas = {s: g["persona"].tolist() for s, g in pool.groupby("split")}

    todo = [j for j in jobs() if j["key"] not in done and tries[j["key"]] < MAX_TRIES]
    if args.attrs:
        todo = [j for j in todo if j["attr"] in args.attrs.split(",")]
    if args.limit:
        todo = todo[: args.limit]
    print(f"작업 {len(todo)}개 (완료 {len(done)}개)")

    with RAW_PATH.open("a") as f:
        for i, job in enumerate(todo):
            rng = random.Random(f"{job['key']}#{tries[job['key']]}")
            persona = rng.choice(personas[job["split"]])
            while True:
                comp = llm.complete("generator", SYSTEM, prompt(job, persona),
                                    max_tokens=80, temp=0.9, top_p=0.95)
                text = clean_output(comp.text)
                ok = check_item(job, repair(job, text, scratch), scratch)
                rec = {**{k: v for k, v in job.items() if k != "desc"}, "persona": persona,
                       "text": text, "accepted": ok, "latency_ms": round(comp.latency_ms)}
                f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
                f.flush()
                tries[job["key"]] += 1
                if ok or tries[job["key"]] >= MAX_TRIES:
                    break
            if (i + 1) % 25 == 0:
                print(f"  {i + 1}/{len(todo)}  최근 지연 {comp.latency_ms:.0f}ms")

    build_outputs(config)


def build_outputs(config: dict) -> None:
    """raw의 모든 시도를 현재 가드레일로 다시 판정한다 (수리·검사 규칙이 바뀌면 소급 적용)."""
    report = GuardrailReport("answers", config["answers"])
    raw = [json.loads(x) for x in RAW_PATH.read_text().splitlines()]
    accepted, seen = [], set()
    for r in raw:
        r["text"] = repair(r, r["text"], report)
        if not check_item(r, r["text"], report):
            continue
        sig = (r["attr"], r.get("value"), r.get("type"), r.get("frame"), r["text"])
        if sig in seen:
            report.add("duplicate", r["key"], f"중복 문장: {r['text'][:30]}")
            continue
        seen.add(sig)
        accepted.append(r)
    OUT_PATH.write_text("".join(json.dumps(r, ensure_ascii=False, default=str) + "\n"
                                for r in accepted))

    # 칸별 확보율 게이트
    target = Counter()
    for j in jobs():
        target[(j["attr"], str(j.get("value")), j.get("type") or j.get("frame"))] += 1
    got = Counter((r["attr"], str(r.get("value")), r.get("type") or r.get("frame"))
                  for r in accepted)
    started = {(r["attr"], str(r.get("value")), r.get("type") or r.get("frame")) for r in raw}
    min_yield = config["answers_gate"]["min_cell_yield"]
    for cell in started:
        if got[cell] < target[cell] * min_yield:
            report.add("cell_yield", "|".join(cell), f"{got[cell]}/{target[cell]}")
    report.write(REPORT_PATH)
    print(report.summary())
    print(f"통과 {len(accepted)}개 / 시도 {len(raw)}개 → {OUT_PATH}")
    if any(f.check == "cell_yield" and f.mode == "hard" for f in report.findings):
        sys.exit(1)


if __name__ == "__main__":
    main()

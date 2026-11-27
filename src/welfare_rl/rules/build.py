"""사람이 검수하는 규칙 원본(configs/services_rules.yaml)을 가드레일로 검사하고 내보낸다.

    uv run python -m welfare_rl.rules.build

산출물:
    data/services/services.jsonl          hard 검사를 통과한 서비스 규칙 (+ 가구 풀 자격 비율)
    data/services/guardrail_report.jsonl  모든 위반·경고
hard 위반이 하나라도 있으면 산출물을 쓰지 않고 종료 코드 1로 끝난다.
"""

from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from pydantic import ValidationError

from welfare_rl.data.schema import load_attributes
from welfare_rl.data.triage_services import clean
from welfare_rl.guardrails.core import GuardrailReport, load_config
from welfare_rl.rules.model import OPERATORS, ServiceRule, evaluate, iter_conditions

RULES_PATH = Path("configs/services_rules.yaml")
SCHEMA_PATH = Path("configs/attributes.yaml")
DETAILS_PATH = Path("data/raw/services/details.jsonl")
POOL_PATH = Path("data/households/pool.parquet")
OUT_PATH = Path("data/services/services.jsonl")
REPORT_PATH = Path("data/services/guardrail_report.jsonl")

INT_ATTRS = {"age", "household_size", "youngest_child_age", "n_children", "n_grandchildren"}


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def load_schema() -> tuple[dict, dict, dict]:
    raw = yaml.safe_load(SCHEMA_PATH.read_text())
    return load_attributes(), raw.get("derived_columns", {}), raw.get("ranges", {})


def observable(attr: str, attrs: dict) -> bool:
    """질문으로 관측되거나(askable), 관측 가능한 속성들로부터 계산되는 속성인지."""
    spec = attrs.get(attr)
    if spec is None:
        return False
    if spec.get("askable"):
        return True
    return bool(spec.get("computed_from")) and all(observable(a, attrs)
                                                   for a in spec["computed_from"])


def number_forms(v: float) -> list[str]:
    """원문에서 수치를 찾을 때 허용하는 표기."""
    if float(v).is_integer():
        n = int(v)
        forms = [str(n), f"{n:,}"]
        if n >= 10_000 and n % 10_000 == 0:
            forms.append(f"{n // 10_000:,}만")
        return forms
    return [f"{v:g}"]


def required_cut(attr: str, op: str, v) -> list[float]:
    """조건이 판정용 구간 경계로 표현되려면 rule_cuts에 있어야 하는 값들."""
    step = 1 if attr in INT_ATTRS else 0
    if op in ("lt", "gte"):
        return [v]
    if op in ("lte", "gt"):
        return [v + step]
    if op == "between":
        return [v[0], v[1] + step]
    if op == "eq" and attr in INT_ATTRS:
        return [v, v + 1]
    return []


def check_service(svc: ServiceRule, source: str | None, schema, report: GuardrailReport,
                  missing_cuts: dict) -> None:
    attrs, derived, ranges = schema
    sid = svc.service_id
    if source is None:
        report.add("source_exists", sid, "details.jsonl에 없는 servId")
        return
    if svc.status == "excluded":
        return

    known = set(attrs) | set(derived)
    for cond in iter_conditions(svc.rule):
        attr = cond["attr"]
        op = next(k for k in cond if k in OPERATORS)
        v = cond[op]
        if attr not in known:
            report.add("attr_known", sid, f"알 수 없는 속성 '{attr}'")
            continue
        spec = attrs.get(attr) or derived[attr]
        # 값 범위
        if "values" in spec:
            vals = v if isinstance(v, list) else [v]
            bad = [x for x in vals if x not in spec["values"]]
            if bad and op != "exists":
                report.add("value_in_domain", sid, f"{attr}: 허용되지 않은 값 {bad}")
        elif spec.get("dtype") == "bool":
            if op not in ("eq", "ne", "exists") or not isinstance(v, bool):
                report.add("value_in_domain", sid, f"{attr}: bool 속성은 eq/ne true|false만")
        else:
            lo, hi = ranges.get(attr) or spec.get("range", [-np.inf, np.inf])
            nums = v if isinstance(v, list) else [v]
            if op != "exists" and any(not (lo <= x <= hi) for x in nums):
                report.add("value_in_domain", sid, f"{attr} {op} {v}: 범위 [{lo}, {hi}] 밖")
        # 임계값 근거
        numeric = isinstance(v, (int, float)) and not isinstance(v, bool)
        if numeric and "note" not in cond and not any(f in source for f in number_forms(v)):
            report.add("thresholds_cited", sid,
                       f"{attr} {op} {v}: 원문에 수치가 없음 (환산값이면 note로 설명)")
        # 구간 경계 정렬
        if "rule_cuts" in spec and op in ("lt", "lte", "gt", "gte", "between", "eq"):
            for cut in required_cut(attr, op, v):
                if cut not in spec["rule_cuts"]:
                    missing_cuts[attr].add(cut)
                    report.add("threshold_aligned", sid,
                               f"{attr} {op} {v}: rule_cuts에 경계 {cut} 없음")
        if not observable(attr, attrs):
            report.add("observable_attrs", sid,
                       f"'{attr}'는 질문으로 관측되지도, 관측값에서 계산되지도 않음")

    if not svc.evidence:
        report.add("evidence_present", sid, "근거 인용 없음")
    for ev in svc.evidence:
        if normalize(ev.quote) not in source:
            report.add("evidence_quoted", sid, f"원문에 없는 인용: {ev.quote[:40]}")

    if svc.examples:
        frame = pd.DataFrame([e.household for e in svc.examples])
        for col in known - set(frame.columns):
            frame[col] = np.nan
        got = evaluate(svc.rule, frame)
        for e, g in zip(svc.examples, got):
            if bool(g) != e.eligible:
                report.add("examples_pass", sid,
                           f"기대 {e.eligible}, 결과 {bool(g)}: {e.household} ({e.why})")


def main() -> None:
    config = load_config()
    report = GuardrailReport("rules", config["rules"])
    sources = {}
    for line in DETAILS_PATH.read_text().splitlines():
        d = json.loads(line)
        sources[d["servId"]] = normalize(
            f"{clean(d.get('tgtrDtlCn'))} {clean(d.get('slctCritCn'))}")

    raw = yaml.safe_load(RULES_PATH.read_text())["services"]
    services: list[ServiceRule] = []
    seen = set()
    for i, item in enumerate(raw):
        sid = item.get("service_id", f"#{i}")
        try:
            svc = ServiceRule(**item)
        except ValidationError as e:
            report.add("schema_valid", sid, str(e).splitlines()[0] + " " + str(e.errors()[0]["msg"]))
            continue
        if sid in seen:
            report.add("unique_ids", sid, "중복 servId")
        seen.add(sid)
        services.append(svc)

    schema = load_schema()
    missing_cuts: dict[str, set] = defaultdict(set)
    for svc in services:
        check_service(svc, sources.get(svc.service_id), schema, report, missing_cuts)

    # 가구 풀에서 자격 비율
    active = [s for s in services if s.status != "excluded"]
    rates = {}
    if POOL_PATH.exists():
        cfg = config["eligibility_rate"]
        pool = pd.read_parquet(POOL_PATH)
        pool = pool.sample(min(cfg["sample"], len(pool)), random_state=0)
        for svc in active:
            try:
                rate = float(evaluate(svc.rule, pool).mean())
            except KeyError as e:
                report.add("attr_known", svc.service_id, f"가구 풀에 없는 컬럼 {e}")
                continue
            rates[svc.service_id] = rate
            if not cfg["min"] <= rate <= cfg["max"]:
                report.add("eligibility_rate", svc.service_id,
                           f"자격 비율 {rate:.2%} (허용 {cfg['min']:.1%}~{cfg['max']:.0%})")

    report.write(REPORT_PATH)
    print(report.summary())
    if missing_cuts:
        print("rule_cuts에 추가가 필요한 경계:",
              {k: sorted(v) for k, v in missing_cuts.items()})
    failed = report.failed_targets()
    if failed:
        print(f"hard 위반 서비스: {sorted(failed)} → 산출물을 쓰지 않습니다 (상세: {REPORT_PATH})")
        sys.exit(1)

    OUT_PATH.write_text("".join(
        json.dumps({**s.model_dump(), "eligibility_rate": rates.get(s.service_id)},
                   ensure_ascii=False) + "\n" for s in services))
    n_ex = len(services) - len(active)
    print(f"서비스 {len(active)}개 (제외 {n_ex}개) → {OUT_PATH}")


if __name__ == "__main__":
    main()

"""규칙 원본 회귀 테스트 — 빌드 가드레일 중 hard 검사가 깨지지 않는지 확인한다."""

import numpy as np
import pandas as pd
import pytest
import yaml

from welfare_rl.guardrails.core import GuardrailReport
from welfare_rl.rules.build import RULES_PATH
from welfare_rl.rules.model import ServiceRule, evaluate

SERVICES = [ServiceRule(**s) for s in yaml.safe_load(RULES_PATH.read_text())["services"]]
ACTIVE = [s for s in SERVICES if s.status != "excluded"]


def test_ids_unique():
    ids = [s.service_id for s in SERVICES]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("svc", [s for s in ACTIVE if s.examples], ids=lambda s: s.name)
def test_golden_examples(svc):
    frame = pd.DataFrame([e.household for e in svc.examples])
    for col in ["income_pct", "youngest_child_age", "age", "monthly_income"]:
        if col not in frame:
            frame[col] = np.nan
    got = evaluate(svc.rule, frame)
    assert list(got) == [e.eligible for e in svc.examples]


def test_missing_values_are_not_eligible():
    rule = {"attr": "youngest_child_age", "lt": 9}
    assert not evaluate(rule, pd.DataFrame({"youngest_child_age": [np.nan]}))[0]


def test_invalid_rule_rejected():
    with pytest.raises(ValueError):
        ServiceRule(service_id="X", name="x", rule={"attr": "age", "gte": 1, "lte": 2})


def test_hard_finding_fails_report():
    report = GuardrailReport("rules", {"a": "hard", "b": "soft", "c": "off"})
    report.add("b", "s1", "warn")
    report.add("c", "s1", "ignored")
    assert report.ok and len(report.findings) == 1
    report.add("a", "s2", "fail")
    assert not report.ok and report.failed_targets() == {"s2"}

import random

import pytest

from welfare_rl.answers.corpus import snap
from welfare_rl.answers.spec import render_age, render_child_age, render_income
from welfare_rl.guardrails.core import GuardrailReport
from welfare_rl.parsers import rule
from welfare_rl.parsers.run import validate

# 한글 수사는 규칙 해석기가 읽지 못하도록 의도한 형식 (실제 발화에 흔하고, LLM 해석기의 이점이 나는 지점)
WORD_NUMERALS = {"한글 수사", "고유어 수사"}


@pytest.mark.parametrize("won", [0, 800_000, 2_300_000, 4_000_000, 12_500_000])
def test_income_clean_and_hard_are_exact_and_rule_parsable(won):
    for seed in range(5):
        for kind in ("clean", "hard"):
            r = render_income(won, kind, random.Random(seed))
            assert r.kind == "exact" and r.value == won
            if r.note in WORD_NUMERALS:
                continue
            got = rule.parse("monthly_income", f"음… {r.text} 정도 돼요.").value
            assert got is not None and abs(got - won) <= 10_000, (kind, r.text, got)


def test_income_vague_is_interval_containing_truth():
    r = render_income(2_300_000, "vague", random.Random(1))
    assert r.kind == "interval" and r.lo <= 2_300_000 <= r.hi


@pytest.mark.parametrize("age", [19, 34, 65, 88])
def test_age_renderings_parse_within_tolerance(age):
    for seed in range(5):
        for kind in ("clean", "hard"):
            r = render_age(age, kind, random.Random(seed))
            if r.note in WORD_NUMERALS:
                continue
            got = rule.parse("age", f"저는 {r.text}이에요").value
            assert abs(got - age) <= max(r.tolerance, 0), (r.text, got)


@pytest.mark.parametrize("c", [0, 1, 5, 9, 14, 17])
def test_child_age_renderings_parse_within_tolerance(c):
    for seed in range(5):
        for kind in ("clean", "hard"):
            r = render_child_age(c, kind, random.Random(seed))
            if r.note in WORD_NUMERALS:
                continue
            got = rule.parse("youngest_child_age", f"막내는 {r.text}요").value
            assert abs(got - c) <= max(r.tolerance, 0), (r.text, got)


def test_snap_to_grid():
    assert snap("monthly_income", 2_340_000) == 2_300_000
    assert snap("age", 64.6) == 65


def test_llm_output_guardrail_falls_back_to_unknown():
    report = GuardrailReport("parses", {"json_valid": "hard", "value_in_domain": "hard",
                                        "unknown_with_value": "soft"})
    assert validate("age", '{"value": 45, "unknown": false}', report, "t") == (45, False, True)
    assert validate("age", "마흔다섯 살입니다", report, "t") == (None, True, False)
    assert validate("age", '{"value": 999, "unknown": false}', report, "t") == (None, True, False)
    assert validate("housing_tenure", '{"value": "반전세", "unknown": false}', report, "t")[2] is False
    assert {f.check for f in report.findings} == {"json_valid", "value_in_domain"}


def test_answer_repair_strips_duplicate_unit_then_passes():
    from welfare_rl.answers.generate import check_item, repair

    report = GuardrailReport("answers", {"placeholder_count": "hard", "no_extra_digits": "hard",
                                         "unit_after_slot": "hard", "unit_repaired": "soft",
                                         "length_bounds": "hard", "hangul_ratio": "hard"})
    job = {"key": "slot|age|normal|0", "mode": "slot", "frame": "normal", "attr": "age"}
    fixed = repair(job, "벌써 {VALUE}살이라네요.", report)
    assert fixed == "벌써 {VALUE}이라네요."
    assert check_item(job, fixed, report)
    assert [f.check for f in report.findings] == ["unit_repaired"]
    assert not check_item(job, "아이는 없습니다.", report)        # 자리표시자 없음 → 버림
    assert not check_item(job, "{VALUE}인데 3년째 일해요.", report)  # 다른 숫자 → 버림


@pytest.mark.parametrize("renderer,value", [(render_age, 45.0), (render_child_age, 7.0),
                                            (render_income, 2_300_000.0)])
def test_renderers_accept_float_grid_values(renderer, value):
    # 코퍼스는 격자값을 float로 넘긴다
    for kind in ("clean", "hard", "vague", "off"):
        for seed in range(10):
            assert renderer(value, kind, random.Random(seed)).text


def test_rule_parser_cannot_read_word_numerals():
    from welfare_rl.answers.spec import native_age, sino

    assert rule.parse("age", f"저는 {native_age(45)}이에요").value is None
    assert rule.parse("monthly_income", f"{sino(230)}만 원 정도요").value is None

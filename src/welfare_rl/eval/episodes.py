"""에피소드 표 수집: 정책별로 같은 가구·seed를 돌리고, 지표와 함께 답변 틀·유형을 기록한다.

틀 = 답변 코퍼스의 source_key (LLM이 쓴 문장 틀). 속성별로 에피소드의 첫 답변에 쓰인 틀을 남긴다.
"""

from __future__ import annotations

from collections.abc import Callable

import pandas as pd

from welfare_rl.answers.spec import TYPES
from welfare_rl.env.welfare_env import CORPUS_PATH, WelfareEnv
from welfare_rl.eval.runner import run_episode
from welfare_rl.guardrails.core import GuardrailReport

SLOT_ATTRS = ("monthly_income", "age", "youngest_child_age")
AUTO, NOT_ASKED = "auto", "not_asked"   # 자동 응답(자녀·배우자 없음) / 그 속성을 묻지 않음


def template_map() -> dict[str, str]:
    corpus = pd.read_parquet(CORPUS_PATH, columns=["answer_id", "source_key"])
    return dict(zip(corpus["answer_id"], corpus["source_key"]))


def episode_table(env: WelfareEnv, policies: dict[str, Callable], households, seeds,
                  report: GuardrailReport, tpl: dict[str, str],
                  on_row: Callable[[str, int, dict], None] | None = None) -> pd.DataFrame:
    """on_row(policy, index, row): 에피소드마다 호출 (재생 검증용). 예외를 던지면 수집이 중단된다."""
    rows = []
    for name, policy in policies.items():
        for i, (h, s) in enumerate(zip(households, seeds)):
            r = run_episode(env, policy, int(h), int(s), report, f"{name}/{h}", capture=True)
            slots = r.pop("slots")
            r.pop("undecided_at_end")
            if on_row is not None:
                on_row(name, i, r)
            row = {"policy": name, **r}
            for a in SLOT_ATTRS:
                first = next((sl for sl in slots if sl["attr"] == a and sl["j"] == 0), None)
                row[f"tpl_{a}"] = NOT_ASKED if first is None else tpl.get(first["answer_id"], AUTO)
                row[f"type_{a}"] = None if first is None else first["type"]
            for t in TYPES:
                row[f"n_{t}"] = sum(sl["type"] == t for sl in slots)
            rows.append(row)
    return pd.DataFrame(rows)

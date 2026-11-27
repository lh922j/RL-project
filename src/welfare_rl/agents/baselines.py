"""비학습 baseline 정책. 모두 관측과 같은 정보(현재 추정·서비스 판정)만 사용한다.

    ask_all          모든 속성을 묻고(규칙 해석기) 추천
    greedy           미결정 서비스가 가장 많이 의존하는 속성부터 묻고, 미결정이 없으면 추천
    greedy_medium    greedy + 모든 답변을 중형 LLM으로 재해석 (해석기 고정)
    threshold        greedy + 신뢰도 임계값 cascade: rule → small → medium → 재확인 (FrugalGPT식)
    voi              threshold와 같지만, 미결정 서비스가 의존하는 속성일 때만 재해석·재확인 (후보 인식 1-step)
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

from welfare_rl.env.welfare_env import ATTRS, LLM_PARSERS, WelfareEnv, canon

Policy = Callable[[WelfareEnv], int]


def reparse_action(env: WelfareEnv, k: int, j: int, parser: str) -> int:
    return 2 * len(ATTRS) + (k * env.cfg.slots + j) * len(LLM_PARSERS) + LLM_PARSERS.index(parser)


def undecided_dependency(env: WelfareEnv) -> np.ndarray:
    """속성별: 미결정 서비스 중 그 속성을 참조하는 서비스 수."""
    undecided = np.isnan(env.service_status())
    dep = np.zeros(len(ATTRS))
    for attrs, u in zip(env.data.service_attrs, undecided):
        if u:
            for k, a in enumerate(ATTRS):
                if a in attrs or (a in ("monthly_income", "household_size") and "income_pct" in attrs):
                    dep[k] += 1
    return dep


def next_question(env: WelfareEnv) -> int | None:
    mask = env.action_mask()
    dep = undecided_dependency(env)
    cands = [k for k in range(len(ATTRS)) if mask[k] and dep[k] > 0]
    return max(cands, key=lambda k: dep[k]) if cands else None


def ask_all(env: WelfareEnv) -> int:
    mask = env.action_mask()
    for k in range(len(ATTRS)):
        if mask[k]:
            return k
    return env.RECOMMEND


def greedy(env: WelfareEnv) -> int:
    k = next_question(env)
    return env.RECOMMEND if k is None else k


def greedy_medium(env: WelfareEnv) -> int:
    mask = env.action_mask()
    for k, slots in enumerate(env.slots):
        for j, slot in enumerate(slots):
            if slot["answer_id"] and "medium" not in slot["parses"]:
                a = reparse_action(env, k, j, "medium")
                if mask[a]:
                    return a
    return greedy(env)


def make_threshold(tau: float = 0.8, candidate_aware: bool = False) -> Policy:
    """신뢰도 임계값 cascade. candidate_aware=True면 미결정 서비스가 의존하는 속성만 보강한다."""

    def policy(env: WelfareEnv) -> int:
        mask = env.action_mask()
        dep = undecided_dependency(env) if candidate_aware else None
        for k, slots in enumerate(env.slots):
            if not slots or (candidate_aware and dep[k] == 0):
                continue
            slot = slots[-1]
            best = None
            for p in ("medium", "small", "rule"):
                if p in slot["parses"]:
                    best = slot["parses"][p]
                    break
            if best[0] is not None and best[1] >= tau:
                continue
            for p in LLM_PARSERS:  # 아직 안 쓴 더 비싼 해석기로
                if p not in slot["parses"] and slot["answer_id"]:
                    a = reparse_action(env, k, len(slots) - 1, p)
                    if mask[a]:
                        return a
            if mask[len(ATTRS) + k]:  # 해석기를 다 써도 모르면 재확인
                return len(ATTRS) + k
        return greedy(env)

    return policy


def make_cascade(tau: float, steps: tuple[str, ...], candidate_aware: bool = False,
                 max_reasks: int = 2) -> Policy:
    """신뢰도 임계값 cascade의 일반형 (튜닝용). 신뢰도가 tau 미만이거나 판단 불가이면 steps 순서대로 보강한다.

    steps의 원소는 "small"·"medium"(그 해석기로 재해석) 또는 "confirm"(재확인). 빈 튜플이면 보강 없음(greedy).
    max_reasks는 속성당 재확인 횟수 상한이다 (환경의 슬롯 3개 → 최대 2).
    steps=("small", "medium", "confirm"), max_reasks=2이면 make_threshold와 같은 행동을 한다.
    """

    def policy(env: WelfareEnv) -> int:
        mask = env.action_mask()
        dep = undecided_dependency(env) if candidate_aware else None
        for k, slots in enumerate(env.slots):
            if not slots or (candidate_aware and dep[k] == 0):
                continue
            slot = slots[-1]
            best = next(slot["parses"][p] for p in ("medium", "small", "rule") if p in slot["parses"])
            if best[0] is not None and best[1] >= tau:
                continue
            for step in steps:
                if step == "confirm":
                    if len(slots) - 1 < max_reasks and mask[len(ATTRS) + k]:
                        return len(ATTRS) + k
                elif step not in slot["parses"] and slot["answer_id"]:
                    a = reparse_action(env, k, len(slots) - 1, step)
                    if mask[a]:
                        return a
        return greedy(env)

    return policy


BASELINES: dict[str, Policy] = {
    "ask_all": ask_all,
    "greedy": greedy,
    "greedy_medium": greedy_medium,
    "threshold": make_threshold(0.8, candidate_aware=False),
    "voi": make_threshold(0.8, candidate_aware=True),
}


def always_handoff(env: WelfareEnv) -> int:
    return env.HANDOFF


def oracle_ask_all(env: WelfareEnv) -> int:
    """참고용 상한: 모든 속성을 묻되, 해석은 항상 정답이라고 가정한다 (환경 내부 값 사용)."""
    mask = env.action_mask()
    for k, attr in enumerate(ATTRS):
        if mask[k]:
            return k
        slot = env.slots[k][-1]
        slot["parses"]["rule"] = (canon(attr, env.true[attr]), 1.0)
    env._status = None
    return env.RECOMMEND


# 비교군이 아니라 해석의 기준점 (상한·자명한 정책)
REFERENCES: dict[str, Policy] = {"always_handoff": always_handoff, "oracle": oracle_ask_all}

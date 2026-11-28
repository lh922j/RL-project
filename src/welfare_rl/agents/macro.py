"""행동 공간: 평면(98개 기본 행동)과 매크로(6개 옵션).

매크로 행동 (계층적 RL의 옵션 단순화)
    ask_next        greedy가 고른 가장 결정적인 미질문 속성을 질문
    reparse_small   초점 속성의 최근 답변을 소형 LLM으로 재해석
    reparse_medium  초점 속성의 최근 답변을 중형 LLM으로 재해석
    confirm         초점 속성을 다시 질문
    recommend / handoff
초점 속성: 이미 물은 속성 중 (미결정 서비스 의존도) × (해석 불확실성)이 가장 큰 것.
질문 순서는 휴리스틱에 맡기고, 정책은 해석기 라우팅·재확인·멈춤만 학습한다.
"""

from __future__ import annotations

import numpy as np

from welfare_rl.agents.baselines import next_question, reparse_action, undecided_dependency
from welfare_rl.env.welfare_env import ATTRS, WelfareEnv

MACROS = ("ask_next", "reparse_small", "reparse_medium", "confirm", "recommend", "handoff")


def best_parse(slot: dict) -> tuple:
    for p in ("medium", "small", "rule"):
        if p in slot["parses"]:
            return slot["parses"][p]
    return (None, 0.0)


def focus_attr(env: WelfareEnv) -> int | None:
    dep = undecided_dependency(env)
    best, score = None, 0.0
    for k, slots in enumerate(env.slots):
        if not slots or dep[k] == 0:
            continue
        key, conf = best_parse(slots[-1])
        uncertainty = 1.0 if key is None else 1.0 - conf
        s = dep[k] * (0.5 + uncertainty)
        if s > score:
            best, score = k, s
    return best


class FlatSpace:
    name = "flat"

    def __init__(self, env: WelfareEnv):
        self.n = env.n_actions
        self.obs_dim = env.obs_dim

    def mask(self, env: WelfareEnv) -> np.ndarray:
        return env.action_mask()

    def to_primitive(self, env: WelfareEnv, a: int) -> int:
        return a

    def obs(self, env: WelfareEnv) -> np.ndarray:
        return env._obs()


class MacroSpace:
    name = "macro"

    def __init__(self, env: WelfareEnv):
        self.n = len(MACROS)
        self.obs_dim = env.obs_dim + len(ATTRS) + 5

    def _parts(self, env: WelfareEnv):
        return focus_attr(env), next_question(env)

    def mask(self, env: WelfareEnv) -> np.ndarray:
        f, q = self._parts(env)
        m = np.zeros(self.n, bool)
        m[0] = q is not None
        if f is not None:
            slot = env.slots[f][-1]
            m[1] = slot["answer_id"] is not None and "small" not in slot["parses"]
            m[2] = slot["answer_id"] is not None and "medium" not in slot["parses"]
            m[3] = len(env.slots[f]) < env.cfg.slots
        m[4] = True
        m[5] = env.cfg.allow_handoff
        return m

    def to_primitive(self, env: WelfareEnv, a: int) -> int:
        f, q = self._parts(env)
        name = MACROS[a]
        if name == "ask_next":
            return q
        if name in ("reparse_small", "reparse_medium"):
            return reparse_action(env, f, len(env.slots[f]) - 1, name.split("_")[1])
        if name == "confirm":
            return len(ATTRS) + f
        return env.RECOMMEND if name == "recommend" else env.HANDOFF

    def obs(self, env: WelfareEnv) -> np.ndarray:
        f = focus_attr(env)
        extra = np.zeros(len(ATTRS) + 5, np.float32)
        if f is not None:
            slot = env.slots[f][-1]
            key, conf = best_parse(slot)
            extra[f] = 1.0
            extra[len(ATTRS):] = [float("small" in slot["parses"]), float("medium" in slot["parses"]),
                                  conf, float(key is None), len(env.slots[f]) / env.cfg.slots]
        return np.concatenate([env._obs(), extra])


def make_macro_reask(tau: float = 0.3):
    """매크로 행동(ask_next · confirm · recommend)만 쓰는 손으로 쓴 정책 — 표현 가능성 점검용.

    초점 속성을 못 읽었으면(판단 불가 또는 신뢰도 < tau) 다시 묻고, 아니면 다음 질문, 없으면 추천.
    """

    def policy(env: WelfareEnv) -> int:
        f = focus_attr(env)
        if f is not None and len(env.slots[f]) < env.cfg.slots:
            key, conf = best_parse(env.slots[f][-1])
            if key is None or conf < tau:
                return len(ATTRS) + f
        q = next_question(env)
        return env.RECOMMEND if q is None else q

    return policy


SPACES = {"flat": FlatSpace, "macro": MacroSpace}

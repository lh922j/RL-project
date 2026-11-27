"""복지서비스 자격 탐색 환경 (gymnasium).

에피소드: 가구 하나를 뽑는다 → 에이전트가 질문·재확인·재해석을 반복한다 → 추천 또는 이관으로 끝난다.
학습 중 LLM 호출은 없다. 답변은 코퍼스에서, 해석 결과는 해석기 캐시에서 조회한다.

행동 (총 2·K + K·S·2 + 2개, K=속성 수, S=슬롯 수)
    ask(k)            속성 k를 처음 질문 (규칙 해석기 자동 적용)          비용 c_ask
    confirm(k)        속성 k를 다시 질문, 새 답변 슬롯 추가                비용 c_confirm
    reparse(k, j, m)  속성 k의 j번째 답변을 LLM 해석기 m(small·medium)으로  비용 c_small·c_medium
    recommend         종료. 추천 결정 규칙으로 서비스 집합 산출
    handoff           상담원 이관 후 종료                                   비용 h

관측에는 시뮬레이터 내부(답변 유형, 실제 값)를 넣지 않는다. info에만 담는다.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import ClassVar

import gymnasium as gym
import numpy as np
import pandas as pd

from welfare_rl.answers.corpus import GRIDS, snap
from welfare_rl.answers.spec import FULL_VALUES, QUESTIONS
from welfare_rl.data.splits import split_of
from welfare_rl.rules.model import evaluate, evaluate_one

ATTRS = list(QUESTIONS)
PARSERS = ("rule", "small", "medium")
LLM_PARSERS = ("small", "medium")
NO_CHILD = "none"           # youngest_child_age: 자녀가 없음을 알고 있음 (모름과 구분)

POOL_PATH = Path("data/households/pool.parquet")
SERVICES_PATH = Path("data/services/services.jsonl")
CORPUS_PATH = Path("data/answers/corpus.parquet")
PARSES_PATH = Path("data/parses/parses.jsonl")
PRIORS_PATH = Path("configs/augment_priors.yaml")


@dataclass
class EnvConfig:
    split: str = "train"
    slots: int = 3
    max_turns: int = 30
    c_ask: float = 0.02
    c_confirm: float = 0.04
    c_parser: dict = field(default_factory=lambda: {"small": 0.01, "medium": 0.05})
    # 1.5: val에서 항상 이관(−0.80)이 최선 baseline(−0.83)과 비슷해지는 값 — 이관이 지배 전략이 되지 않게 한다
    handoff_cost: float = 1.5
    handoff_accuracy: float = 0.95
    lambda_fp: float = 1.0
    lambda_fn: float = 2.0
    allow_handoff: bool = True          # ablation: False면 이관 행동을 마스킹
    # 질문에 대한 답변 유형 분포. 재확인은 더 분명한 답이 나올 가능성이 높다.
    ask_mix: dict = field(default_factory=lambda: {"clean": 0.4, "hard": 0.3, "vague": 0.2, "off": 0.1})
    confirm_mix: dict = field(default_factory=lambda: {"clean": 0.6, "hard": 0.25, "vague": 0.1, "off": 0.05})

    @property
    def threshold(self) -> float:
        """기대 보상을 최대화하는 추천 임계값 (보상 정규화 전 기준)."""
        return self.lambda_fp / (1 + self.lambda_fp + self.lambda_fn)


def median_income_table() -> dict[int, float]:
    import yaml
    vals = yaml.safe_load(PRIORS_PATH.read_text())["median_income_2026"]["values"]
    return {int(k): float(v) for k, v in vals.items()}


def income_pct(monthly: float, size: int, table: dict[int, float]) -> float:
    return monthly / table[min(int(size), max(table))] * 100


# ── 값 정규화 ────────────────────────────────────────────────────
def canon(attr: str, value) -> str:
    """코퍼스·해석기·실제 값을 같은 문자열 키로 맞춘다."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return NO_CHILD
    if attr in GRIDS:
        return str(float(snap(attr, float(value))))
    if attr in ("household_size", "n_kids"):
        return str(int(float(value)))
    if isinstance(value, (bool, np.bool_)):
        return str(bool(value))
    return str(value)


def encode(attr: str, key: str | None) -> float:
    """관측용 수치 인코딩 (0~1 근처)."""
    if key is None:
        return 0.0
    if key == NO_CHILD:
        return -1.0
    if attr == "monthly_income":
        return float(key) / 10_000_000
    if attr in ("age", "youngest_child_age"):
        return float(key) / 100
    if attr in ("household_size", "n_kids"):
        return float(key) / 6
    values = [str(v) for v in FULL_VALUES[attr]]
    return values.index(key) / max(1, len(values) - 1) if key in values else 0.0


def parsed_to_truthy(attr: str, key: str):
    """추정 문자열 키 → 규칙 평가용 값."""
    if key == NO_CHILD:
        return np.nan
    if attr in GRIDS or attr in ("household_size", "n_kids"):
        return float(key)
    if key in ("True", "False"):
        return key == "True"
    return key


# ── 3값 규칙 평가 (참 / 거짓 / 모름) ─────────────────────────────
def eval3(node: dict, est: dict):
    if "all" in node:
        vals = [eval3(c, est) for c in node["all"]]
        return False if False in vals else (None if None in vals else True)
    if "any" in node:
        vals = [eval3(c, est) for c in node["any"]]
        return True if True in vals else (None if None in vals else False)
    if "not" in node:
        v = eval3(node["not"], est)
        return None if v is None else not v
    if node["attr"] not in est:
        return None
    return bool(evaluate_one(node, est[node["attr"]]))


def rule_attrs(node: dict) -> set[str]:
    if "all" in node or "any" in node:
        return set().union(*(rule_attrs(c) for c in node.get("all", node.get("any"))))
    if "not" in node:
        return rule_attrs(node["not"])
    return {node["attr"]}


def truth_frame(pool: pd.DataFrame, median: dict[int, float]) -> pd.DataFrame:
    """가구 풀 → 환경의 실제 값 표 (격자 반올림·상한 적용, income_pct 재계산)."""
    t = pd.DataFrame({
        "age": pool["age"].map(lambda v: snap("age", v)).to_numpy(),
        "sex": pool["sex"].to_numpy(),
        "household_size": np.minimum(pool["household_size"], 6).to_numpy(),
        "n_kids": np.minimum(pool["n_kids"], 3).to_numpy(),
        "youngest_child_age": pool["youngest_child_age"].map(
            lambda v: v if pd.isna(v) else snap("youngest_child_age", v)).to_numpy(),
        "spouse": pool["spouse"].to_numpy(),
        "spouse_employed": pool["spouse_employed"].to_numpy(),
        "single_parent": pool["single_parent"].to_numpy(),
        "lives_with_parents": pool["lives_with_parents"].to_numpy(),
        "employment": pool["employment"].to_numpy(),
        "housing_tenure": pool["housing_tenure"].to_numpy(),
        "monthly_income": pool["monthly_income"].map(lambda v: snap("monthly_income", v)).to_numpy(),
    })
    t["income_pct"] = [income_pct(m, s, median)
                       for m, s in zip(t["monthly_income"], t["household_size"])]
    return t




def load_truth(split: str) -> pd.DataFrame:
    pool = pd.read_parquet(POOL_PATH)
    pool = pool[pool["uuid"].map(split_of) == split]
    return truth_frame(pool, median_income_table()).reset_index(drop=True)


class EnvData:
    """한 분할의 환경 데이터 (가구 실제 값, 정답 자격, 답변 색인, 해석 캐시)."""

    def __init__(self, split: str):
        self.median = median_income_table()
        self.services = [s for s in map(json.loads, SERVICES_PATH.open()) if s["status"] != "excluded"]
        self.service_attrs = [rule_attrs(s["rule"]) for s in self.services]

        pool = pd.read_parquet(POOL_PATH)
        pool["split"] = pool["uuid"].map(split_of)
        train = truth_frame(pool[pool["split"] == "train"], self.median)
        self.base_rate = np.array([evaluate(s["rule"], train).mean() for s in self.services])
        self.truth = truth_frame(pool[pool["split"] == split], self.median).reset_index(drop=True)
        self.eligible = np.column_stack([evaluate(s["rule"], self.truth) for s in self.services])

        corpus = pd.read_parquet(CORPUS_PATH)
        corpus = corpus[corpus["split"] == split]
        self.text = dict(zip(corpus["answer_id"], corpus["text"]))
        self.answer_type = dict(zip(corpus["answer_id"], corpus["type"]))
        self.index: dict[tuple, list[str]] = {}
        for aid, attr, kind, tv in zip(corpus["answer_id"], corpus["attr"], corpus["type"],
                                       corpus["true_value"]):
            self.index.setdefault((attr, kind, canon(attr, parsed_to_truthy(attr, tv))),
                                  []).append(aid)
        self.parses: dict[tuple, tuple] = {}
        ids = set(self.text)
        for rec in map(json.loads, PARSES_PATH.open()):
            if rec["answer_id"] in ids:
                key = None if rec["unknown"] or rec["value"] is None else canon(rec["attr"], rec["value"])
                self.parses[(rec["answer_id"], rec["parser"])] = (key, rec["confidence"])

class WelfareEnv(gym.Env):
    metadata: ClassVar[dict] = {"render_modes": []}

    def __init__(self, config: EnvConfig | None = None, data: EnvData | None = None):
        self.cfg = config or EnvConfig()
        self.data = data or EnvData(self.cfg.split)
        K, S = len(ATTRS), self.cfg.slots
        self.n_actions = 2 * K + K * S * len(LLM_PARSERS) + 2
        self.RECOMMEND, self.HANDOFF = self.n_actions - 2, self.n_actions - 1
        self.action_space = gym.spaces.Discrete(self.n_actions)
        n_svc = len(self.data.services)
        self.obs_dim = K * (2 + S * len(PARSERS) * 4 + 1) + K + 6 + 3 * n_svc + 1
        self.observation_space = gym.spaces.Box(-np.inf, np.inf, (self.obs_dim,), np.float32)

    # ── 행동 인덱스 ──────────────────────────────────────────────
    def decode(self, a: int) -> tuple:
        K, S = len(ATTRS), self.cfg.slots
        if a < K:
            return ("ask", a)
        if a < 2 * K:
            return ("confirm", a - K)
        if a < self.RECOMMEND:
            r = a - 2 * K
            k, rest = divmod(r, S * len(LLM_PARSERS))
            j, m = divmod(rest, len(LLM_PARSERS))
            return ("reparse", k, j, LLM_PARSERS[m])
        return ("recommend",) if a == self.RECOMMEND else ("handoff",)

    def action_mask(self) -> np.ndarray:
        K, S = len(ATTRS), self.cfg.slots
        mask = np.zeros(self.n_actions, dtype=bool)
        for k in range(K):
            n = len(self.slots[k])
            mask[k] = n == 0
            mask[K + k] = 0 < n < S
            for j in range(n):
                for mi, m in enumerate(LLM_PARSERS):
                    if m not in self.slots[k][j]["parses"]:
                        mask[2 * K + (k * S + j) * len(LLM_PARSERS) + mi] = True
        mask[self.RECOMMEND] = True
        mask[self.HANDOFF] = self.cfg.allow_handoff
        return mask

    # ── 에피소드 ─────────────────────────────────────────────────
    def reset(self, *, seed: int | None = None, options: dict | None = None):
        super().reset(seed=seed)
        n = len(self.data.truth)
        self.hid = int(options["household"]) if options and "household" in options else int(self.np_random.integers(n))
        self.true = self.data.truth.iloc[self.hid]
        self.E = self.data.eligible[self.hid]
        self.slots: list[list[dict]] = [[] for _ in ATTRS]
        self.turns, self.cost = 0, 0.0
        self._status = None
        return self._obs(), self._info()

    def _answer(self, k: int, mix: dict) -> dict:
        attr = ATTRS[k]
        truth = self.true[attr]
        if attr == "youngest_child_age" and pd.isna(truth):
            return {"answer_id": None, "type": "clean", "parses": {p: (NO_CHILD, 1.0) for p in PARSERS}}
        if attr == "spouse_employed" and not self.true["spouse"]:
            return {"answer_id": None, "type": "clean", "parses": {p: ("False", 1.0) for p in PARSERS}}
        key = canon(attr, truth)
        kinds = list(mix)
        kind = kinds[self.np_random.choice(len(kinds), p=np.array(list(mix.values())) / sum(mix.values()))]
        ids = self.data.index.get((attr, kind, key)) or self.data.index.get((attr, "clean", key))
        if not ids:  # 코퍼스에 없는 값 → 규칙 해석기가 정답을 읽는 평이한 답으로 대체
            return {"answer_id": None, "type": "clean", "parses": {"rule": (key, 1.0)}}
        aid = ids[self.np_random.integers(len(ids))]
        return {"answer_id": aid, "type": self.data.answer_type[aid],
                "parses": {"rule": self.data.parses.get((aid, "rule"), (None, 0.0))}}

    def step(self, action: int):
        if not self.action_mask()[action]:
            raise ValueError(f"마스킹된 행동 {self.decode(action)}")
        act = self.decode(action)
        self.turns += 1
        self._status = None
        reward, terminated = 0.0, False
        if act[0] == "ask":
            self.slots[act[1]].append(self._answer(act[1], self.cfg.ask_mix))
            reward = -self.cfg.c_ask
        elif act[0] == "confirm":
            self.slots[act[1]].append(self._answer(act[1], self.cfg.confirm_mix))
            reward = -self.cfg.c_confirm
        elif act[0] == "reparse":
            _, k, j, m = act
            slot = self.slots[k][j]
            slot["parses"][m] = (self.data.parses.get((slot["answer_id"], m), (None, 0.0))
                                 if slot["answer_id"] else slot["parses"]["rule"])
            reward = -self.cfg.c_parser[m]
        elif act[0] == "recommend":
            reward, terminated = self._terminal_reward(self.recommendation()), True
        else:
            reward, terminated = self._handoff_reward(), True
        self.cost -= min(reward, 0.0) if not terminated else 0.0
        truncated = not terminated and self.turns >= self.cfg.max_turns
        if truncated:  # 턴 상한 → 현재 정보로 강제 추천
            reward += self._terminal_reward(self.recommendation())
        return self._obs(), reward, terminated, truncated, self._info()

    # ── 추정과 추천 ──────────────────────────────────────────────
    def estimate(self) -> dict:
        """속성별 현재 추정. 최근 슬롯부터, 비싼 해석기부터, 판단 불가가 아닌 첫 값."""
        est = {}
        for k, attr in enumerate(ATTRS):
            for slot in reversed(self.slots[k]):
                for p in ("medium", "small", "rule"):
                    key = slot["parses"].get(p, (None, 0.0))[0]
                    if key is not None:
                        est[attr] = parsed_to_truthy(attr, key)
                        break
                if attr in est:
                    break
        if "monthly_income" in est and "household_size" in est:
            est["income_pct"] = income_pct(est["monthly_income"], est["household_size"], self.data.median)
        return est

    def service_status(self) -> np.ndarray:
        """서비스별 3값 판정 (1 참, 0 거짓, nan 모름). 상태가 바뀔 때까지 캐시한다."""
        if self._status is None:
            est = self.estimate()
            out = [eval3(s["rule"], est) for s in self.data.services]
            self._status = np.array([np.nan if v is None else float(v) for v in out])
        return self._status

    def recommendation(self) -> np.ndarray:
        status = self.service_status()
        p = np.where(np.isnan(status), self.data.base_rate, status)
        return p > self.cfg.threshold

    def _score(self, rec: np.ndarray) -> float:
        tp = int(np.sum(rec & self.E))
        fp = int(np.sum(rec & ~self.E))
        fn = int(np.sum(~rec & self.E))
        return (tp - self.cfg.lambda_fp * fp - self.cfg.lambda_fn * fn) / max(1, int(self.E.sum()))

    def _terminal_reward(self, rec: np.ndarray) -> float:
        return self._score(rec)

    def _handoff_reward(self) -> float:
        n = max(1, int(self.E.sum()))
        perfect = self.E.sum() / n
        miss_all = -self.cfg.lambda_fn * self.E.sum() / n
        return (self.cfg.handoff_accuracy * perfect + (1 - self.cfg.handoff_accuracy) * miss_all
                - self.cfg.handoff_cost)

    # ── 관측 ─────────────────────────────────────────────────────
    def _obs(self) -> np.ndarray:
        S = self.cfg.slots
        feats = []
        est = self.estimate()
        for k, attr in enumerate(ATTRS):
            feats += [len(self.slots[k]) / S, 1.0 if attr in est else 0.0]
            for j in range(S):
                slot = self.slots[k][j] if j < len(self.slots[k]) else None
                for p in PARSERS:
                    got = slot["parses"].get(p) if slot else None
                    if got is None:
                        feats += [0.0, 0.0, 0.0, 0.0]
                    else:
                        key, conf = got
                        feats += [1.0, 1.0 if key is None else 0.0, conf, encode(attr, key)]
            keys = {s["parses"][p][0] for s in self.slots[k] for p in s["parses"]
                    if s["parses"][p][0] is not None}
            feats.append(1.0 if len(keys) > 1 else 0.0)   # 해석기·슬롯 간 불일치
        status = self.service_status()
        undecided = np.isnan(status)
        dep = [np.mean([attr in a for a, u in zip(self.data.service_attrs, undecided) if u])
               if undecided.any() else 0.0 for attr in ATTRS]
        feats += dep
        n = len(status)
        rec = self.recommendation()
        feats += [np.nansum(status == 1) / n, np.nansum(status == 0) / n, undecided.sum() / n,
                  self.turns / self.cfg.max_turns, self.cost, float(rec.sum()) / n]
        # 서비스별 판정(참·거짓·모름)과 현재 추천 여부 — 어느 서비스가 불확실한지 정책이 볼 수 있게
        feats += list(np.nan_to_num(status, nan=0.0)) + list(undecided.astype(float)) + list(rec.astype(float))
        feats.append(self.expected_score())
        return np.asarray(feats, dtype=np.float32)

    def expected_score(self) -> float:
        """지금 추천하면 기대 점수 (미결정 서비스에 train 기저율 대입). baseline과 같은 정보만 쓴다."""
        status = self.service_status()
        p = np.where(np.isnan(status), self.data.base_rate, status)
        rec = p > self.cfg.threshold
        gain = np.where(rec, p - self.cfg.lambda_fp * (1 - p), -self.cfg.lambda_fn * p)
        return float(gain.sum() / max(1.0, p.sum()))

    def _info(self) -> dict:
        return {"action_mask": self.action_mask(), "household": self.hid,
                "answer_types": [[s["type"] for s in sl] for sl in self.slots]}

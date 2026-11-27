"""S1 정확성 검증: 축소판 MDP를 DP로 정확히 풀고, 같은 MDP에서 tabular Q-learning이 수렴하는지 본다.

    uv run python -m welfare_rl.agents.small_mdp

축소판: 속성 4개(구간으로 관측, 노이즈 없음), 서비스 6개.
    상태   속성별 관측 구간 (모르면 None)
    행동   ask(속성) / recommend
    추천   현재 상태와 일치하는 train 가구들의 경험분포로 서비스별 최적 결정 (모든 정책 공통)
    보상   ask: -c, recommend: (TP − λ_fp·FP − λ_fn·FN) / max(1, |E|)
rule_cuts가 규칙 임계값과 정렬돼 있으므로(가드레일 threshold_aligned) 자격은 구간만으로 정확히 결정된다.
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path

import numpy as np

from welfare_rl.data.schema import bin_series
from welfare_rl.env.welfare_env import SERVICES_PATH, load_truth
from welfare_rl.rules.model import evaluate

ATTRS = ("income_pct", "age", "housing_tenure", "youngest_child_age")
SERVICES = ("생계급여(맞춤형 급여)", "주거급여(맞춤형 급여)", "주택담보노후연금보증", "아동수당 지급",
            "인플루엔자 국가예방접종 지원사업", "가정양육수당 지원사업")
OUT = Path("runs/s1/result.json")


class SmallMDP:
    def __init__(self, cost: float = 0.02, lambda_fp: float = 1.0, lambda_fn: float = 2.0,
                 split: str = "train"):
        truth = load_truth(split)
        services = {s["name"]: s for s in map(json.loads, SERVICES_PATH.open())}
        rules = [services[n]["rule"] for n in SERVICES]
        self.E = np.column_stack([evaluate(r, truth) for r in rules])
        bins = {a: (bin_series(a, truth[a]) if a != "housing_tenure" else truth[a]).astype(str)
                for a in ATTRS}
        self.X = np.column_stack([bins[a].to_numpy() for a in ATTRS])
        self.values = [sorted(set(self.X[:, i])) for i in range(len(ATTRS))]
        self.w = 1.0 / np.maximum(1, self.E.sum(1))        # 보상 정규화 가중치
        self.cost, self.lfp, self.lfn = cost, lambda_fp, lambda_fn
        self._decisions: dict[tuple, np.ndarray] = {}
        # 구간 조합별 자격이 하나로 정해지는지 (정렬 성질 확인)
        keys = ["|".join(r) for r in self.X]
        self.consistent = all(len({tuple(e) for e in self.E[np.array(keys) == k]}) == 1
                              for k in set(keys))

    def members(self, state: tuple) -> np.ndarray:
        m = np.ones(len(self.X), bool)
        for i, v in enumerate(state):
            if v is not None:
                m &= self.X[:, i] == v
        return m

    def decision(self, state: tuple) -> np.ndarray:
        """상태에서 서비스별 최적 추천 결정 (상태와 일치하는 가구의 가중 기대 이득 비교)."""
        if state not in self._decisions:
            m = self.members(state)
            w, E = self.w[m], self.E[m]
            self._decisions[state] = ((w[:, None] * np.where(E, 1.0, -self.lfp)).sum(0)
                                      > (w[:, None] * np.where(E, -self.lfn, 0.0)).sum(0))
        return self._decisions[state]

    def recommend_value(self, state: tuple) -> float:
        m = self.members(state)
        w, E = self.w[m], self.E[m]
        gain_rec = (w[:, None] * np.where(E, 1.0, -self.lfp)).sum(0)
        gain_not = (w[:, None] * np.where(E, -self.lfn, 0.0)).sum(0)
        return float(np.maximum(gain_rec, gain_not).sum() / m.sum())

    def transitions(self, state: tuple, i: int) -> list[tuple[float, tuple]]:
        m = self.members(state)
        vals, counts = np.unique(self.X[m, i], return_counts=True)
        out = []
        for v, c in zip(vals, counts):
            nxt = list(state)
            nxt[i] = v
            out.append((c / m.sum(), tuple(nxt)))
        return out

    def solve(self) -> tuple[float, dict]:
        """유한 비순환 MDP의 Bellman 최적 방정식을 역방향으로 정확히 푼다."""
        policy = {}

        @cache
        def V(state: tuple) -> float:
            best, act = self.recommend_value(state), "recommend"
            for i, v in enumerate(state):
                if v is None:
                    q = -self.cost + sum(p * V(s2) for p, s2 in self.transitions(state, i))
                    if q > best + 1e-12:
                        best, act = q, ATTRS[i]
            policy[state] = act
            return best

        root = (None,) * len(ATTRS)
        return V(root), policy

    def policy_value(self, policy) -> float:
        """정책(state → 'recommend'|속성)의 정확한 기대 가치."""
        @cache
        def V(state: tuple) -> float:
            a = policy(state)
            if a == "recommend":
                return self.recommend_value(state)
            i = ATTRS.index(a)
            return -self.cost + sum(p * V(s2) for p, s2 in self.transitions(state, i))
        return V((None,) * len(ATTRS))

    def greedy_policy(self):
        """1-step 전망 greedy: 질문 후 기대 추천 가치 − 비용이 가장 큰 속성을 묻고, 지금 추천보다 낫지 않으면 멈춘다."""
        def policy(state: tuple) -> str:
            now = self.recommend_value(state)
            best, act = now, "recommend"
            for i, v in enumerate(state):
                if v is None:
                    q = -self.cost + sum(p * self.recommend_value(s2)
                                         for p, s2 in self.transitions(state, i))
                    if q > best + 1e-12:
                        best, act = q, ATTRS[i]
            return act
        return policy

    def q_learning(self, episodes: int, eps_start: float = 0.5, eps_end: float = 0.01,
                   seed: int = 0) -> dict:
        """탐험률은 선형 감소, 학습률은 (s, a) 방문 횟수의 −0.6승 (Robbins–Monro 조건)."""
        rng = np.random.default_rng(seed)
        Q: dict[tuple, dict] = {}
        visits: dict[tuple, int] = {}

        def actions(state):
            return ["recommend"] + [ATTRS[i] for i, v in enumerate(state) if v is None]

        for ep in range(episodes):
            eps = eps_start + (eps_end - eps_start) * ep / max(1, episodes - 1)
            h = rng.integers(len(self.X))
            state = (None,) * len(ATTRS)
            while True:
                q = Q.setdefault(state, {a: 0.0 for a in actions(state)})
                a = (rng.choice(list(q)) if rng.random() < eps else max(q, key=q.get))
                visits[(state, a)] = visits.get((state, a), 0) + 1
                alpha = visits[(state, a)] ** -0.6
                if a == "recommend":
                    # 추천의 즉시 보상: 이 가구에 대해 상태 기반 최적 결정을 적용한 점수
                    rec = self.decision(state)
                    e = self.E[h]
                    r = (np.sum(rec & e) - self.lfp * np.sum(rec & ~e)
                         - self.lfn * np.sum(~rec & e)) * self.w[h]
                    q[a] += alpha * (r - q[a])
                    break
                i = ATTRS.index(a)
                nxt = list(state)
                nxt[i] = self.X[h, i]
                nxt = tuple(nxt)
                q2 = Q.setdefault(nxt, {b: 0.0 for b in actions(nxt)})
                q[a] += alpha * (-self.cost + max(q2.values()) - q[a])
                state = nxt
        return Q


def main() -> None:
    mdp = SmallMDP()
    print(f"가구 {len(mdp.X):,}, 속성 {ATTRS}, 서비스 {len(SERVICES)}개, "
          f"구간→자격 일관성 {'OK' if mdp.consistent else '위반'}")
    v_star, pi = mdp.solve()
    v_none = mdp.recommend_value((None,) * len(ATTRS))
    v_all = mdp.policy_value(lambda s: next((ATTRS[i] for i, v in enumerate(s) if v is None),
                                            "recommend"))
    print(f"DP 최적 V* = {v_star:.4f} | 질문 없이 추천 {v_none:.4f} | 모두 질문 {v_all:.4f}")
    print(f"루트 최적 행동: {pi[(None,) * len(ATTRS)]}")
    v_greedy = mdp.policy_value(mdp.greedy_policy())
    print(f"S3 음성 대조: 1-step greedy {v_greedy:.4f}, DP 대비 갭 {v_star - v_greedy:.4f} "
          f"({(v_star - v_greedy) / abs(v_star):.1%})")

    curve = []
    for n in (2_000, 10_000, 50_000, 200_000):
        Q = mdp.q_learning(n, seed=0)
        greedy = lambda s, Q=Q: (max(Q[s], key=Q[s].get) if s in Q else "recommend")
        v = mdp.policy_value(greedy)
        curve.append({"episodes": n, "value": round(v, 5), "gap": round(v_star - v, 5)})
        print(f"Q-learning {n:>7} 에피소드: 정책 가치 {v:.4f}, DP 대비 갭 {v_star - v:.4f}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"v_star": v_star, "v_recommend_now": v_none, "v_ask_all": v_all,
                               "v_greedy_1step": v_greedy,
                               "consistent_bins": mdp.consistent, "q_learning": curve},
                              ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

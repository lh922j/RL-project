"""축소판 MDP 알고리즘 사다리 — configs/posthoc.yaml [rl_extension.small_mdp_ladder].

    uv run python -m welfare_rl.agents.small_ladder

정답(DP 최적값)을 아는 축소판에서 계획(정책 반복·가치 반복)과 표본 기반 제어(MC·Sarsa·Q-learning·Dyna-Q)가
같은 최적값으로 가는지 확인한다. 평가는 탐욕 정책의 정확한 기대 가치(policy_value)로 한다.
"""

from __future__ import annotations

import json
import time
from functools import cache
from pathlib import Path

import numpy as np

from welfare_rl.agents.small_mdp import ATTRS, SmallMDP

OUT = Path("runs/s1/ladder.json")
ROOT = (None,) * len(ATTRS)
BUDGETS = (2_000, 10_000, 50_000, 200_000)
SEEDS = (0, 1, 2)


def actions(state: tuple) -> list[str]:
    return ["recommend"] + [ATTRS[i] for i, v in enumerate(state) if v is None]


def reachable(mdp: SmallMDP) -> list[tuple]:
    seen, stack = {ROOT}, [ROOT]
    while stack:
        s = stack.pop()
        for i, v in enumerate(s):
            if v is None:
                for _, s2 in mdp.transitions(s, i):
                    if s2 not in seen:
                        seen.add(s2)
                        stack.append(s2)
    return list(seen)


def q_values(mdp: SmallMDP, s: tuple, V: dict) -> dict[str, float]:
    q = {"recommend": mdp.recommend_value(s)}
    for i, v in enumerate(s):
        if v is None:
            q[ATTRS[i]] = -mdp.cost + sum(p * V[s2] for p, s2 in mdp.transitions(s, i))
    return q


def value_iteration(mdp: SmallMDP, states: list[tuple], tol: float = 1e-12) -> dict:
    V, sweeps = dict.fromkeys(states, 0.0), 0
    while True:
        new = {s: max(q_values(mdp, s, V).values()) for s in states}   # 동기식 갱신
        delta = max(abs(new[s] - V[s]) for s in states)
        V, sweeps = new, sweeps + 1
        if delta < tol:
            break
    pi = {s: max((q := q_values(mdp, s, V)), key=q.get) for s in states}
    return {"value": mdp.policy_value(lambda s: pi[s]), "sweeps": sweeps}


def policy_iteration(mdp: SmallMDP, states: list[tuple], tol: float = 1e-12) -> dict:
    pi, rounds, eval_sweeps = dict.fromkeys(states, "recommend"), 0, 0
    while True:
        V = dict.fromkeys(states, 0.0)
        while True:                                                     # 반복 정책 평가
            new = {s: q_values(mdp, s, V)[pi[s]] for s in states}
            delta = max(abs(new[s] - V[s]) for s in states)
            V, eval_sweeps = new, eval_sweeps + 1
            if delta < tol:
                break
        new_pi = {}
        for s in states:                                                # 탐욕 개선 (동률이면 기존 행동 유지)
            q = q_values(mdp, s, V)
            best = max(q, key=q.get)
            new_pi[s] = pi[s] if q[pi[s]] >= q[best] - 1e-12 else best
        rounds += 1
        if new_pi == pi:
            break
        pi = new_pi
    return {"value": mdp.policy_value(lambda s: pi[s]), "improvements": rounds, "eval_sweeps": eval_sweeps}


class Sampler:
    """표본 기반 방법이 공유하는 환경 접근: 가구를 하나 뽑고 행동의 결과(보상, 다음 상태)를 돌려준다."""

    def __init__(self, mdp: SmallMDP, rng: np.random.Generator):
        self.mdp, self.rng = mdp, rng

    def reset(self) -> tuple:
        self.h = int(self.rng.integers(len(self.mdp.X)))
        return ROOT

    def step(self, state: tuple, a: str) -> tuple[float, tuple | None]:
        m = self.mdp
        if a == "recommend":
            rec, e = m.decision(state), m.E[self.h]
            r = (np.sum(rec & e) - m.lfp * np.sum(rec & ~e) - m.lfn * np.sum(~rec & e)) * m.w[self.h]
            return float(r), None
        i = ATTRS.index(a)
        nxt = list(state)
        nxt[i] = m.X[self.h, i]
        return -m.cost, tuple(nxt)


def control(mdp: SmallMDP, algo: str, episodes: int, seed: int, eps_start: float = 0.5,
            eps_end: float = 0.01, planning: int = 5) -> float:
    """algo ∈ {mc, sarsa, q, dyna}. 탐험률 선형 감소(GLIE에 가깝게), 학습률은 방문 횟수의 −0.6승 (MC는 1/N)."""
    rng = np.random.default_rng(seed)
    env = Sampler(mdp, rng)
    Q: dict[tuple, dict[str, float]] = {}
    N: dict[tuple, int] = {}
    model: dict[tuple, list] = {}
    keys: list[tuple] = []

    def qs(s):
        return Q.setdefault(s, dict.fromkeys(actions(s), 0.0))

    def pick(s, eps):
        q = qs(s)
        return str(rng.choice(list(q))) if rng.random() < eps else max(q, key=q.get)

    def alpha(s, a):
        N[(s, a)] = N.get((s, a), 0) + 1
        return 1.0 / N[(s, a)] if algo == "mc" else N[(s, a)] ** -0.6

    for ep in range(episodes):
        eps = eps_start + (eps_end - eps_start) * ep / max(1, episodes - 1)
        s = env.reset()
        a = pick(s, eps)
        traj = []
        while True:
            r, s2 = env.step(s, a)
            a2 = None if s2 is None else pick(s2, eps)
            if algo == "mc":
                traj.append((s, a, r))
            else:
                if s2 is None:
                    target = r
                elif algo == "sarsa":
                    target = r + qs(s2)[a2]                    # on-policy: 실제로 고른 다음 행동
                else:
                    target = r + max(qs(s2).values())          # off-policy: 탐욕 행동
                qs(s)[a] += alpha(s, a) * (target - qs(s)[a])
                if algo == "dyna":
                    if (s, a) not in model:
                        model[(s, a)] = []
                        keys.append((s, a))
                    model[(s, a)].append((r, s2))               # 표 형태의 표본 모델
                    for _ in range(planning):                   # 모델에서 뽑은 가상 경험으로 추가 갱신
                        ps, pa = keys[int(rng.integers(len(keys)))]
                        outs = model[(ps, pa)]
                        pr, ps2 = outs[int(rng.integers(len(outs)))]
                        tgt = pr if ps2 is None else pr + max(qs(ps2).values())
                        qs(ps)[pa] += N[(ps, pa)] ** -0.6 * (tgt - qs(ps)[pa])
            if s2 is None:
                break
            s, a = s2, a2
        if algo == "mc":                                        # 에피소드가 끝난 뒤 실제 리턴으로 갱신 (γ = 1)
            G = 0.0
            for s, a, r in reversed(traj):
                G += r
                qs(s)[a] += alpha(s, a) * (G - qs(s)[a])
    return mdp.policy_value(lambda s: max(Q[s], key=Q[s].get) if s in Q else "recommend")


def cached(mdp: SmallMDP) -> SmallMDP:
    """전이와 추천 가치는 상태만의 함수이므로 한 번만 계산한다 (반복 갱신에서 수천 번 다시 쓰인다)."""
    mdp.transitions = cache(mdp.transitions)
    mdp.recommend_value = cache(mdp.recommend_value)
    return mdp


def main() -> None:
    mdp = cached(SmallMDP())
    v_star, _ = mdp.solve()
    states = reachable(mdp)
    out = {"v_star": v_star, "states": len(states),
           "value_iteration": value_iteration(mdp, states),
           "policy_iteration": policy_iteration(mdp, states), "sampled": {}}
    for k in ("value_iteration", "policy_iteration"):
        out[k]["gap"] = v_star - out[k]["value"]
        print(k, out[k])
    for algo in ("mc", "sarsa", "q", "dyna"):
        rows = []
        for n in BUDGETS:
            t0 = time.time()
            vals = [control(mdp, algo, n, seed) for seed in SEEDS]
            rows.append({"episodes": n, "values": vals, "mean": float(np.mean(vals)),
                         "gap_rel": float((v_star - np.mean(vals)) / abs(v_star))})
            print(f"{algo:>5} {n:>7} 에피소드: 가치 {np.mean(vals):.4f} (갭 {rows[-1]['gap_rel']:.1%}) "
                  f"{time.time() - t0:.0f}s", flush=True)
            OUT.parent.mkdir(parents=True, exist_ok=True)
            out["sampled"][algo] = rows
            OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2))
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

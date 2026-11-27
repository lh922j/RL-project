"""학습된 정책이 무엇을 배웠는지: 답변 유형별 행동 분포 (val — test는 재평가하지 않는다).

    uv run python -m welfare_rl.eval.behavior -n 2000

답변 슬롯마다 유형(clean/hard/vague/off)과, 그 슬롯에 정책이 적용한 행동(소형·중형 재해석, 재확인)을
집계한다. RL은 5 seed를 합쳐 집계한다. 출력: runs/eval/behavior_val.json, docs/figures/behavior.png
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from welfare_rl.agents.baselines import BASELINES
from welfare_rl.agents.dqn import RUNS, load_policy
from welfare_rl.answers.spec import TYPES
from welfare_rl.env.welfare_env import EnvConfig, EnvData, WelfareEnv
from welfare_rl.eval.runner import run_episode
from welfare_rl.guardrails.core import GuardrailReport

OUT = Path("runs/eval/behavior_val.json")
ACTIONS = ("small", "medium", "confirmed_after")


def collect(policy, env: WelfareEnv, households, report) -> dict:
    counts = {t: defaultdict(int) for t in TYPES}
    undecided, questions = [], []
    for h in households:
        row = run_episode(env, policy, int(h), int(h), report, str(h), capture=True)
        for sl in row["slots"]:  # 자녀·배우자 없음 자동 응답도 clean 슬롯으로 포함된다
            c = counts[sl["type"]]
            c["n"] += 1
            for a in ACTIONS:
                c[a] += sl[a]
        undecided.append(row["undecided_at_end"])
        questions.append(row["asks"] + row["confirms"])
    rates = {t: {a: round(c[a] / c["n"], 4) if c["n"] else None for a in ACTIONS} | {"n": c["n"]}
             for t, c in counts.items()}
    return {"rates": rates, "undecided_at_end": float(np.mean(undecided)),
            "questions": float(np.mean(questions))}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("-n", type=int, default=2000)
    args = ap.parse_args()
    data = EnvData("val")
    env = WelfareEnv(EnvConfig(split="val", allow_handoff=False), data)
    hh = np.random.default_rng(3).choice(len(data.truth), size=args.n, replace=False)
    report = GuardrailReport("agent", {"masked_action": "hard", "turn_limit": "soft",
                                       "prior_only_rec": "soft"})
    out = {}
    for name in ("threshold", "voi", "greedy_medium"):
        out[name] = collect(BASELINES[name], env, hh, report)
    seeds = []
    for s in range(5):
        seeds.append(collect(load_policy(RUNS / f"macro_nohandoff_s{s}" / "best.pt"), env, hh, report))
    out["rl_macro_nohandoff"] = {
        "rates": {t: {a: round(float(np.mean([x["rates"][t][a] for x in seeds])), 4) for a in ACTIONS}
                  | {"n": int(np.mean([x["rates"][t]["n"] for x in seeds]))} for t in TYPES},
        "rates_sd": {t: {a: round(float(np.std([x["rates"][t][a] for x in seeds], ddof=1)), 4)
                         for a in ACTIONS} for t in TYPES},
        "undecided_at_end": float(np.mean([x["undecided_at_end"] for x in seeds])),
        "questions": float(np.mean([x["questions"] for x in seeds]))}
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2))
    for name, r in out.items():
        print(f"\n[{name}] 질문 {r['questions']:.2f}, 종료 시 미결정 서비스 {r['undecided_at_end']:.2f}")
        for t in TYPES:
            x = r["rates"][t]
            print(f"  {t:6s} n={x['n']:>6}  소형 {x['small']:.2f}  중형 {x['medium']:.2f}  재확인 {x['confirmed_after']:.2f}")


if __name__ == "__main__":
    main()

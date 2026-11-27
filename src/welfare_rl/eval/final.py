"""test 분할 최종 평가 — 프로토콜상 한 번만 실행한다.

    uv run python -m welfare_rl.eval.final -n 10000

실험 단계 가드레일 (hard): runs/eval/test/LOCK 이 있으면 실행을 거부한다.
결과를 본 뒤 모델·하이퍼파라미터를 고쳐 test를 다시 쓰는 것을 막는다.

산출물: runs/eval/test/{<policy>.jsonl, final.json, LOCK}
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

import numpy as np

from welfare_rl.agents.baselines import BASELINES, REFERENCES
from welfare_rl.agents.dqn import RUNS, load_policy
from welfare_rl.env.welfare_env import EnvConfig, EnvData
from welfare_rl.eval.runner import evaluate_policies

OUT = Path("runs/eval/test")
LOCK = OUT / "LOCK"
GROUPS = {"macro_dqn": "macro_s{}", "macro_dqn_nohandoff": "macro_nohandoff_s{}"}
SEEDS = range(5)
REFERENCE_BASELINE = "greedy_medium"
# 양측 95% t 임계값 (자유도 1~9) — seed 수가 적어 표로 충분하다
T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262}


def seed_ci(values: list[float]) -> dict:
    v = np.asarray(values)
    half = T975[len(v) - 1] * v.std(ddof=1) / np.sqrt(len(v)) if len(v) > 1 else 0.0
    q = np.sort(v)
    iqm = q[len(q) // 4: len(q) - len(q) // 4].mean()   # 중간 50% 평균 (rliable IQM)
    return {"mean": round(float(v.mean()), 4), "ci95": round(float(half), 4),
            "iqm": round(float(iqm), 4), "per_seed": [round(float(x), 4) for x in v]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("-n", type=int, default=10_000)
    args = ap.parse_args()
    if LOCK.exists():
        raise SystemExit(f"test 평가는 이미 실행됨 ({LOCK.read_text().strip()}) — 프로토콜상 재실행 금지")
    OUT.mkdir(parents=True, exist_ok=True)
    LOCK.write_text(f"{datetime.now().isoformat(timespec='seconds')} n={args.n}\n")

    policies = {**BASELINES, **REFERENCES, "flat_dqn_demo": load_policy(RUNS / "v2_demo" / "best.pt")}
    for group, pattern in GROUPS.items():
        for s in SEEDS:
            policies[f"{group}_s{s}"] = load_policy(RUNS / pattern.format(s) / "best.pt")

    data = EnvData("test")
    summary = evaluate_policies(policies, "test", args.n, seed=7, config=EnvConfig(split="test"),
                                data=data)
    returns = {name: np.array([json.loads(x)["return"] for x in (OUT / f"{name}.jsonl").open()])
               for name in policies}
    base = returns[REFERENCE_BASELINE]

    result = {"n_households": args.n, "policies": summary, "seed_aggregate": {}}
    for group in GROUPS:
        names = [f"{group}_s{s}" for s in SEEDS]
        agg = {m: seed_ci([summary[n][m] for n in names])
               for m in ("return", "f1", "precision", "recall", "questions", "parse_cost",
                         "handoff_rate")}
        agg["paired_diff_vs_" + REFERENCE_BASELINE] = seed_ci(
            [float((returns[n] - base).mean()) for n in names])
        result["seed_aggregate"][group] = agg

    (OUT / "final.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"\n{'policy':26s} {'return':>8s} {'f1':>6s} {'질문':>5s} {'해석비용':>8s} {'이관':>6s}")
    for name, s in summary.items():
        if "_s" in name and name.split("_s")[-1].isdigit():
            continue
        print(f"{name:26s} {s['return']:+8.3f} {s['f1']:6.3f} {s['questions']:5.1f} "
              f"{s['parse_cost']:8.3f} {s['handoff_rate']:6.1%}")
    for group, agg in result["seed_aggregate"].items():
        r, d = agg["return"], agg["paired_diff_vs_" + REFERENCE_BASELINE]
        print(f"{group + ' (5 seeds)':26s} {r['mean']:+8.3f}±{r['ci95']:.3f} "
              f"f1 {agg['f1']['mean']:.3f} 질문 {agg['questions']['mean']:.1f} "
              f"해석비용 {agg['parse_cost']['mean']:.3f} 이관 {agg['handoff_rate']['mean']:.1%} | "
              f"vs {REFERENCE_BASELINE} {d['mean']:+.3f}±{d['ci95']:.3f}")


if __name__ == "__main__":
    main()

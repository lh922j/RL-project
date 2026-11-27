"""baseline cascade 튜닝 후 val 재비교 — configs/posthoc.yaml [cascade_tuning] (val 탐색, test 미사용).

    uv run python -m welfare_rl.eval.cascade_tune

1. train 2,000가구에서 (tau × 보강 순서 × 후보 인식) 격자를 평가해 평균 보상이 가장 높은 설정을 고른다.
2. val 보고용 2,000가구(체크포인트 선택에 쓴 400가구 제외)에서 RL 5 seed와 비교한다.
3. 사전 등록한 문구 규칙을 적용한다.
산출물: runs/eval/cascade_tune.json, runs/eval/val_posthoc/episodes.parquet, docs/cascade_tuning.md
"""

from __future__ import annotations

import json
from itertools import product
from pathlib import Path

import numpy as np
import yaml

from welfare_rl.agents.baselines import BASELINES, make_cascade
from welfare_rl.agents.dqn import RUNS, load_policy
from welfare_rl.env.welfare_env import EnvConfig, EnvData, WelfareEnv
from welfare_rl.eval.episodes import episode_table, template_map
from welfare_rl.eval.runner import run_episode
from welfare_rl.eval.template_analysis import POSTHOC, analyze, render
from welfare_rl.guardrails.core import GuardrailReport, load_config

OUT_JSON = Path("runs/eval/cascade_tune.json")
VAL_DIR = Path("runs/eval/val_posthoc")
OUT_MD = Path("docs/cascade_tuning.md")
SEED = 20261128
N = 2000
SELECTION_SEED, SELECTION_N = 1234, 400   # dqn.evaluate_val이 체크포인트 선택에 쓴 가구
RL_RUNS = [f"macro_dqn_nohandoff_s{s}" for s in range(5)]
B = 5000


def grid(spec: dict) -> list[dict]:
    return [{"tau": t, "steps": tuple(s), "candidate_aware": c}
            for t, s, c in product(spec["tau"], spec["steps"], spec["candidate_aware"])]


def tune(spec: dict, report: GuardrailReport) -> tuple[dict, list[dict]]:
    env = WelfareEnv(EnvConfig(split="train"), EnvData("train"))
    rng = np.random.default_rng(SEED)
    hh = rng.choice(len(env.data.truth), size=N, replace=False)
    seeds = rng.integers(1 << 31, size=N)
    rows = []
    for cfg in grid(spec["grid"]):
        policy = make_cascade(**cfg)
        rets = [run_episode(env, policy, int(h), int(s), report, "tune")["return"]
                for h, s in zip(hh, seeds)]
        rows.append({**cfg, "steps": list(cfg["steps"]), "train_return": float(np.mean(rets))})
    rows.sort(key=lambda r: -r["train_return"])
    return rows[0], rows


def val_report_set(n_val: int) -> tuple[np.ndarray, np.ndarray]:
    """val 보고용 가구: DQN 체크포인트 선택에 쓴 400가구를 뺀 나머지에서 2,000가구."""
    used = set(np.random.default_rng(SELECTION_SEED).choice(n_val, size=SELECTION_N, replace=False))
    rest = np.array([i for i in range(n_val) if i not in used])
    rng = np.random.default_rng(SEED)
    return rng.choice(rest, size=N, replace=False), rng.integers(1 << 31, size=N)


def boot_ci(d: np.ndarray, rng: np.random.Generator) -> list[float]:
    boot = d[rng.integers(0, len(d), (B, len(d)))].mean(1)
    return [float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))]


def main() -> None:
    spec = yaml.safe_load(POSTHOC.read_text())["cascade_tuning"]
    report = GuardrailReport("agent", load_config()["agent"])
    best, table = tune(spec, report)
    print(f"튜닝 완료: 설정 {len(table)}개, 최고 {best}")

    data = EnvData("val")
    env = WelfareEnv(EnvConfig(split="val"), data)
    hh, seeds = val_report_set(len(data.truth))
    tuned = make_cascade(best["tau"], tuple(best["steps"]), best["candidate_aware"])
    policies = {"threshold": BASELINES["threshold"], "voi": BASELINES["voi"],
                "greedy_medium": BASELINES["greedy_medium"], "cascade_tuned": tuned}
    policies |= {r: load_policy(RUNS / r.replace("macro_dqn_nohandoff", "macro_nohandoff") / "best.pt")
                 for r in RL_RUNS}
    df = episode_table(env, policies, hh, seeds, report, template_map())
    VAL_DIR.mkdir(parents=True, exist_ok=True)
    df.to_parquet(VAL_DIR / "episodes.parquet", index=False)

    wide = df.pivot(index="household", columns="policy", values="return")
    rl = wide[RL_RUNS].mean(axis=1)
    brng = np.random.default_rng(0)
    gaps = {c: {"mean": float((rl - wide[c]).mean()), "ci95_household": boot_ci((rl - wide[c]).to_numpy(), brng)}
            for c in ("threshold", "cascade_tuned", "greedy_medium", "voi")}
    g0, g1 = gaps["threshold"]["mean"], gaps["cascade_tuned"]["mean"]
    closure = 1 - g1 / g0
    tmpl = analyze(df, RL_RUNS, ["cascade_tuned", "threshold", "greedy_medium", "voi"])
    rob = tmpl["robustness"]
    rl_more_robust = rob["rl"]["range"] < rob["cascade_tuned"]["range"]
    lo = gaps["cascade_tuned"]["ci95_household"][0]
    if lo <= 0:
        verdict = "튜닝한 규칙과 차이 없음. 이 설정에서는 RL까지 필요하지 않다"
    elif closure >= 0.5:
        verdict = ("차이의 절반 이상이 baseline 튜닝으로 사라진다. "
                   + ("주 주장을 강건성으로 옮긴다 (RL의 틀별 보상 범위가 더 좁음)" if rl_more_robust
                      else "강건성 주장도 성립하지 않는다 (RL의 틀별 보상 범위가 더 좁지 않음)"))
    else:
        verdict = "튜닝 후에도 차이의 절반 이상이 남는다. 크기는 범위로 보고한다"

    means = df.groupby("policy")["return"].mean()
    summary = {"best": best, "grid": table,
               "val_report_set": {"n": N, "excluded_selection_households": SELECTION_N},
               "val_returns": {**{c: float(means[c]) for c in policies if c not in RL_RUNS},
                               "rl_mean": float(means[RL_RUNS].mean()),
                               "rl_by_seed": [float(means[r]) for r in RL_RUNS]},
               "gaps": gaps, "closure": float(closure), "rl_more_robust": bool(rl_more_robust),
               "robustness": rob, "verdict": verdict}
    OUT_JSON.write_text(json.dumps(summary, ensure_ascii=False, indent=2))

    ci = gaps["cascade_tuned"]["ci95_household"]
    tuned_line = (f"- 튜닝한 설정 (train {N}가구 최고): tau={best['tau']}, "
                  f"보강 순서={' → '.join(best['steps'])}, 후보 인식={best['candidate_aware']} "
                  f"(train 보상 {best['train_return']:+.3f})")
    gap_line = (f"- 차이(RL − 기존 threshold): {g0:+.3f} / 차이(RL − 튜닝한 cascade): {g1:+.3f} "
                f"[가구 bootstrap {ci[0]:+.3f}, {ci[1]:+.3f}] / 줄어든 비율 {closure:.0%}")
    head = ["# cascade 튜닝 후 val 재비교 (자동 생성 — val 탐색, test 미사용)", "",
            "규칙: `configs/posthoc.yaml` [cascade_tuning].", "", f"**판정: {verdict}**", "",
            tuned_line, gap_line, "- 가구 bootstrap 구간은 틀 변동을 담지 못하므로 하한으로만 읽는다.", "",
            "## val 보고용 가구 평균 보상", "", "| 정책 | 보상 |", "|---|---|"]
    head += [f"| {c} | {float(means[c]):+.3f} |" for c in policies if c not in RL_RUNS]
    head += [f"| 매크로 DQN (5 seed 평균) | {float(means[RL_RUNS].mean()):+.3f} |", "",
             "## train 격자 상위 8개", "", "| tau | 보강 순서 | 후보 인식 | train 보상 |", "|---|---|---|---|"]
    head += [f"| {r['tau']} | {' → '.join(r['steps'])} | {r['candidate_aware']} | {r['train_return']:+.3f} |"
             for r in table[:8]]
    body = render(tmpl, "val 보고용 2,000가구").split("\n", 2)[2]
    OUT_MD.write_text("\n".join(head) + "\n\n" + body)
    print(f"판정: {verdict}")
    print(f"gap 기존 {g0:+.3f} → 튜닝 {g1:+.3f} (줄어든 비율 {closure:.0%}), "
          f"틀별 범위 RL {rob['rl']['range']:.3f} vs 튜닝 cascade {rob['cascade_tuned']['range']:.3f}")


if __name__ == "__main__":
    main()

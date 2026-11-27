"""평가 러너: 모든 정책을 같은 가구·같은 seed로 실행하고(쌍체 비교) 지표를 집계한다.

    uv run python -m welfare_rl.eval.runner --policies ask_all,greedy,threshold,voi --split val -n 2000

에이전트 단계 가드레일 (configs/guardrails.yaml [agent])
    masked_action   마스킹된 행동 선택 → hard (실행 중단)
    turn_limit      턴 상한 도달 → soft
    prior_only_rec  판정이 '모름'인 서비스를 기저율만으로 추천 → soft (근거 없는 추천 감시)

산출물: runs/eval/<split>/<policy>.jsonl (에피소드별), runs/eval/<split>/summary.json
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from pathlib import Path

import numpy as np

from welfare_rl.agents.baselines import BASELINES, REFERENCES
from welfare_rl.env.welfare_env import ATTRS, EnvConfig, EnvData, WelfareEnv
from welfare_rl.guardrails.core import GuardrailReport, load_config

OUT_DIR = Path("runs/eval")


def run_episode(env: WelfareEnv, policy: Callable, household: int, seed: int,
                report: GuardrailReport, tag: str, capture: bool = False) -> dict:
    """capture=True면 에피소드 끝의 답변 슬롯(유형·사용한 해석기·재확인 여부)을 함께 반환한다."""
    env.reset(seed=seed, options={"household": household})
    total, n_ask, n_confirm, parse_cost, done = 0.0, 0, 0, 0.0, False
    while not done:
        a = policy(env)
        if not env.action_mask()[a]:
            report.add("masked_action", tag, f"{env.decode(a)}")
            raise RuntimeError(f"{tag}: 마스킹된 행동 {env.decode(a)}")
        kind = env.decode(a)
        if kind[0] in ("recommend", "handoff"):
            final_status = env.service_status().copy()
            # 이관은 상담원이 판정하므로 정답 집합으로 집계한다 (보상에는 오판 확률 ρ가 반영됨)
            rec = env.recommendation() if kind[0] == "recommend" else env.E.copy()
        _, r, term, trunc, _ = env.step(a)
        total += r
        n_ask += kind[0] == "ask"
        n_confirm += kind[0] == "confirm"
        if kind[0] == "reparse":
            parse_cost += env.cfg.c_parser[kind[3]]
        done = term or trunc
        if trunc:
            report.add("turn_limit", tag, "턴 상한 도달")
            final_status, rec = env.service_status(), env.recommendation()
    E = env.E
    tp, fp, fn = int((rec & E).sum()), int((rec & ~E).sum()), int((~rec & E).sum())
    prior_only = int((rec & np.isnan(final_status)).sum()) if kind[0] != "handoff" else 0
    if prior_only:
        report.add("prior_only_rec", tag, f"근거 없이 기저율로 {prior_only}개 추천")
    row = {"household": household, "seed": seed, "return": total, "tp": tp, "fp": fp, "fn": fn,
            "n_eligible": int(E.sum()), "asks": n_ask, "confirms": n_confirm,
            "parse_cost": parse_cost, "turns": env.turns, "handoff": kind[0] == "handoff",
            "prior_only": prior_only}
    if capture:
        row["slots"] = [{"attr": ATTRS[k], "j": j, "type": sl["type"], "answer_id": sl["answer_id"],
                         "small": "small" in sl["parses"], "medium": "medium" in sl["parses"],
                         "confirmed_after": j + 1 < len(slots)}
                        for k, slots in enumerate(env.slots) for j, sl in enumerate(slots)]
        row["undecided_at_end"] = int(np.isnan(final_status).sum()) if kind[0] != "handoff" else None
    return row


def summarize(rows: list[dict]) -> dict:
    numeric = [k for k in rows[0] if k not in ("slots", "undecided_at_end")]  # capture 항목 제외
    a = {k: np.array([r[k] for r in rows], dtype=float) for k in numeric}
    tp, fp, fn = a["tp"].sum(), a["fp"].sum(), a["fn"].sum()
    precision = tp / max(1, tp + fp)
    recall = tp / max(1, tp + fn)
    ret = a["return"]
    boot = np.random.default_rng(0).choice(ret, (1000, len(ret))).mean(1)
    return {"episodes": len(rows), "return": round(ret.mean(), 4),
            "return_ci95": [round(float(np.percentile(boot, 2.5)), 4),
                            round(float(np.percentile(boot, 97.5)), 4)],
            "precision": round(precision, 4), "recall": round(recall, 4),
            "f1": round(2 * precision * recall / max(1e-9, precision + recall), 4),
            "questions": round((a["asks"] + a["confirms"]).mean(), 2),
            "parse_cost": round(a["parse_cost"].mean(), 4), "turns": round(a["turns"].mean(), 2),
            "handoff_rate": round(a["handoff"].mean(), 4),
            "prior_only_per_ep": round(a["prior_only"].mean(), 3)}


def evaluate_policies(policies: dict[str, Callable], split: str, n: int, seed: int = 0,
                      config: EnvConfig | None = None, data: EnvData | None = None) -> dict:
    cfg = config or EnvConfig(split=split)
    env = WelfareEnv(cfg, data or EnvData(split))
    rng = np.random.default_rng(seed)
    households = rng.choice(len(env.data.truth), size=min(n, len(env.data.truth)), replace=False)
    seeds = rng.integers(1 << 31, size=len(households))
    report = GuardrailReport("agent", load_config()["agent"])
    out_dir = OUT_DIR / split
    out_dir.mkdir(parents=True, exist_ok=True)
    summary = {}
    for name, policy in policies.items():
        rows = [run_episode(env, policy, int(h), int(s), report, f"{name}/{h}")
                for h, s in zip(households, seeds)]
        (out_dir / f"{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        summary[name] = summarize(rows)
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    report.write(out_dir / "guardrail_report.jsonl")
    print(report.summary())
    return summary


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--policies", default=",".join(BASELINES))
    ap.add_argument("--split", default="val")
    ap.add_argument("-n", type=int, default=1000)
    ap.add_argument("--handoff-cost", type=float, default=None)
    args = ap.parse_args()
    known = {**BASELINES, **REFERENCES}
    policies = {}
    for p in args.policies.split(","):
        if p.startswith("dqn:"):  # dqn:<run 이름> → runs/dqn/<이름>/best.pt
            from welfare_rl.agents.dqn import RUNS, load_policy
            policies[p] = load_policy(RUNS / p[4:] / "best.pt")
        else:
            policies[p] = known[p]
    cfg = EnvConfig(split=args.split)
    if args.handoff_cost is not None:
        cfg.handoff_cost = args.handoff_cost
    summary = evaluate_policies(policies, args.split, args.n, config=cfg)
    cols = ["return", "return_ci95", "f1", "precision", "recall", "questions", "parse_cost",
            "turns", "prior_only_per_ep"]
    print(f"{'policy':14s} " + " ".join(f"{c:>12s}" for c in cols))
    for name, s in summary.items():
        print(f"{name:14s} " + " ".join(f"{s[c]!s:>12s}" for c in cols))


if __name__ == "__main__":
    main()

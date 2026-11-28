"""재확인 비용 실험 — configs/posthoc.yaml [confirm_cost_experiment] (val 탐색, test 미사용).

    uv run python -m welfare_rl.eval.confirm_cost tune --level 0.2       # train에서 규칙 격자 탐색
    uv run python -m welfare_rl.agents.dqn --space macro --no-handoff --c-confirm 0.2 \\
        --name cc0.2_s0 --seed 0 --steps 200000 --eps-decay 40000 --eval-every 50000 \\
        --eval-episodes 200 --patience 999999 --save-last               # 수준별 RL (마지막 체크포인트)
    uv run python -m welfare_rl.eval.confirm_cost evaluate --level 0.2   # val 보고용 가구에서 비교
    uv run python -m welfare_rl.eval.confirm_cost report                 # 전체 판정 → docs/confirm_cost.md
"""

from __future__ import annotations

import argparse
import json
from itertools import product
from pathlib import Path

import numpy as np
import yaml

from welfare_rl.agents.baselines import make_cascade
from welfare_rl.agents.dqn import RUNS, load_policy
from welfare_rl.agents.macro import make_macro_reask
from welfare_rl.env.welfare_env import EnvConfig, EnvData, WelfareEnv
from welfare_rl.eval.cascade_tune import SEED, N, boot_ci, val_report_set
from welfare_rl.eval.episodes import episode_table, template_map
from welfare_rl.eval.runner import run_episode
from welfare_rl.eval.template_analysis import POSTHOC, analyze
from welfare_rl.guardrails.core import GuardrailReport, load_config

OUT = Path("runs/eval/confirm_cost")
OUT_MD = Path("docs/confirm_cost.md")
RL_RUNS = [f"rl_s{s}" for s in range(5)]


def spec() -> dict:
    return yaml.safe_load(POSTHOC.read_text())["confirm_cost_experiment"]


def env_config(level: float, split: str) -> EnvConfig:
    return EnvConfig(split=split, c_confirm=level, allow_handoff=False)


def rule_grid(space: dict) -> list[dict]:
    """격자를 펼친다. 결과가 같은 설정(보강 없음의 tau, 재확인 없는 순서의 상한)은 하나로 합친다."""
    seen, out = set(), []
    for tau, steps, aware, cap in product(space["tau"], space["steps"], space["candidate_aware"],
                                          space["max_reasks"]):
        steps = tuple(steps)
        cfg = {"tau": tau, "steps": steps, "candidate_aware": aware, "max_reasks": cap}
        if not steps:
            cfg = {"tau": space["tau"][0], "steps": (), "candidate_aware": False, "max_reasks": 2}
        elif "confirm" not in steps:
            cfg["max_reasks"] = 2
        key = tuple(cfg.values())
        if key not in seen:
            seen.add(key)
            out.append(cfg)
    return out


def tune(level: float) -> None:
    report = GuardrailReport("agent", load_config()["agent"])
    env = WelfareEnv(env_config(level, "train"), EnvData("train"))
    rng = np.random.default_rng(SEED)
    hh = rng.choice(len(env.data.truth), size=N, replace=False)
    seeds = rng.integers(1 << 31, size=N)
    rows = []
    for cfg in rule_grid(spec()["rule_search_space"]):
        policy = make_cascade(**cfg)
        rets = [run_episode(env, policy, int(h), int(s), report, "tune")["return"]
                for h, s in zip(hh, seeds)]
        rows.append({**cfg, "steps": list(cfg["steps"]), "train_return": float(np.mean(rets))})
    rows.sort(key=lambda r: -r["train_return"])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"tune_{level}.json").write_text(json.dumps({"level": level, "best": rows[0], "grid": rows},
                                                       ensure_ascii=False, indent=2))
    print(f"[{level}] 설정 {len(rows)}개, 최고 {rows[0]}")


def level_verdict(ci: list[float], template_rows: list[dict]) -> dict:
    judged = [r for r in template_rows if r["verdict"] != "표본 부족"]
    win = sum(r["verdict"] == "우세" for r in judged)
    loss = sum(r["verdict"] == "열세" for r in judged)
    tie = len(judged) - win - loss
    n = max(1, len(judged))
    if ci[0] > 0 and win / n >= 2 / 3:
        label = "rl_wins"
    elif ci[1] < 0 and loss / n >= 2 / 3:
        label = "rule_wins"
    else:
        label = "unclear"
    return {"label": label, "templates": len(judged), "win": win, "tie": tie, "loss": loss}


def evaluate(level: float) -> None:
    best = json.loads((OUT / f"tune_{level}.json").read_text())["best"]
    report = GuardrailReport("agent", load_config()["agent"])
    data = EnvData("val")
    env = WelfareEnv(env_config(level, "val"), data)
    hh, seeds = val_report_set(len(data.truth))
    policies = {
        "rule_tuned": make_cascade(best["tau"], tuple(best["steps"]), best["candidate_aware"],
                                   best["max_reasks"]),
        "rule_confirm_only": make_cascade(0.3, ("confirm",), False, 2),
    }
    policies |= {r: load_policy(RUNS / f"cc{level}_s{i}" / "last.pt") for i, r in enumerate(RL_RUNS)}
    df = episode_table(env, policies, hh, seeds, report, template_map())
    df.to_parquet(OUT / f"episodes_{level}.parquet", index=False)

    wide = df.pivot(index="household", columns="policy", values="return")
    gap = (wide[RL_RUNS].mean(axis=1) - wide["rule_tuned"]).to_numpy()
    ci = boot_ci(gap, np.random.default_rng(0))
    tmpl = analyze(df, RL_RUNS, ["rule_tuned"])
    rows = [r for rows in tmpl["comparators"]["rule_tuned"]["by_template"].values() for r in rows]
    verdict = level_verdict(ci, rows)
    means = df.groupby("policy")["return"].mean()
    stats = df.assign(grp=df["policy"].str.replace(r"_s\d$", "", regex=True)).groupby("grp")[
        ["asks", "confirms", "parse_cost"]].mean()
    result = {"level": level, "rule": best, "returns": {
                  "rule_tuned": float(means["rule_tuned"]),
                  "rule_confirm_only": float(means["rule_confirm_only"]),
                  "rl_mean": float(means[RL_RUNS].mean()),
                  "rl_by_seed": [float(means[r]) for r in RL_RUNS]},
              "gap": float(gap.mean()), "gap_ci95_household": ci, "verdict": verdict,
              "template_wording": tmpl["comparators"]["rule_tuned"]["wording"],
              "by_type": tmpl["by_type"]["rule_tuned"],
              "behavior": {g: {k: round(float(v), 3) for k, v in row.items()}
                           for g, row in stats.iterrows()}}
    (OUT / f"result_{level}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"[{level}] 규칙 {means['rule_tuned']:+.3f} / RL {means[RL_RUNS].mean():+.3f} / "
          f"gap {gap.mean():+.3f} [{ci[0]:+.3f}, {ci[1]:+.3f}] → {verdict}")


def diagnose(level: float) -> None:
    """train 틀에서 RL과 규칙을 나란히 평가한다 (train_diagnostic)."""
    best = json.loads((OUT / f"tune_{level}.json").read_text())["best"]
    report = GuardrailReport("agent", load_config()["agent"])
    env = WelfareEnv(env_config(level, "train"), EnvData("train"))
    rng = np.random.default_rng(SEED + 1)
    hh = rng.choice(len(env.data.truth), size=N, replace=False)
    seeds = rng.integers(1 << 31, size=N)
    policies = {
        "rule_tuned": make_cascade(best["tau"], tuple(best["steps"]), best["candidate_aware"],
                                   best["max_reasks"]),
        "rule_medium_only": make_cascade(0.3, ("medium",), False, 2),
        "rule_confirm_only": make_cascade(0.3, ("confirm",), False, 2),
    }
    policies |= {r: load_policy(RUNS / f"cc{level}_s{i}" / "last.pt") for i, r in enumerate(RL_RUNS)}
    rets = {name: np.array([run_episode(env, pol, int(h), int(s), report, name)["return"]
                            for h, s in zip(hh, seeds)]) for name, pol in policies.items()}
    rl = np.mean([rets[r] for r in RL_RUNS], axis=0)
    brng = np.random.default_rng(0)
    out = {"level": level, "returns": {k: float(v.mean()) for k, v in rets.items() if k not in RL_RUNS}}
    out["returns"]["rl_mean"] = float(rl.mean())
    out["returns"]["rl_by_seed"] = [float(rets[r].mean()) for r in RL_RUNS]
    for ref in ("rule_tuned", "rule_medium_only", "rule_confirm_only"):
        d = rl - rets[ref]
        out[f"gap_vs_{ref}"] = {"mean": float(d.mean()), "ci95_household": boot_ci(d, brng)}
    ci = out["gap_vs_rule_tuned"]["ci95_household"]
    out["reading"] = "rl_below_rule" if ci[1] < 0 else "rl_at_least_rule"
    (OUT / f"train_diag_{level}.json").write_text(json.dumps(out, ensure_ascii=False, indent=2))
    print(f"[{level}] train: 규칙 {out['returns']['rule_tuned']:+.3f} / RL {rl.mean():+.3f} / "
          f"gap {out['gap_vs_rule_tuned']['mean']:+.3f} [{ci[0]:+.3f}, {ci[1]:+.3f}] → {out['reading']}")


def express(level: float) -> None:
    """매크로 행동만 쓰는 손으로 쓴 정책이 규칙과 RL 사이 어디에 오는지 잰다 (expressibility_check)."""
    report = GuardrailReport("agent", load_config()["agent"])
    rule = make_cascade(0.3, ("confirm",), False, 2)   # 0.04·0.1에서 튜닝으로 뽑힌 규칙
    policies = {"rule": rule, "macro_reask": make_macro_reask(0.3)}
    policies |= {r: load_policy(RUNS / f"cc{level}_s{i}" / "last.pt") for i, r in enumerate(RL_RUNS)}
    out = {"level": level}
    for split in ("train", "val"):
        data = EnvData(split)
        env = WelfareEnv(env_config(level, split), data)
        if split == "train":
            rng = np.random.default_rng(SEED + 1)
            hh = rng.choice(len(data.truth), size=N, replace=False)
            seeds = rng.integers(1 << 31, size=N)
        else:
            hh, seeds = val_report_set(len(data.truth))
        means = {name: float(np.mean([run_episode(env, pol, int(h), int(s), report, name)["return"]
                                      for h, s in zip(hh, seeds)])) for name, pol in policies.items()}
        rl = float(np.mean([means[r] for r in RL_RUNS]))
        rec = (means["macro_reask"] - rl) / (means["rule"] - rl)
        reading = "expressible" if rec >= 0.8 else ("not_expressible" if rec <= 0.2 else "both")
        out[split] = {"rule": means["rule"], "macro_reask": means["macro_reask"], "rl": rl,
                      "recovered": float(rec), "reading": reading}
        print(f"[{level}/{split}] 규칙 {means['rule']:+.3f} / 매크로 수동 {means['macro_reask']:+.3f} / "
              f"RL {rl:+.3f} → 회복 {rec:.0%} ({reading})")
    (OUT / f"express_{level}.json").write_text(json.dumps(out, ensure_ascii=False, indent=2))


def diagnose_report() -> None:
    sp = spec()
    order = sp["levels"]["realistic"] + sp["levels"]["stress"]
    lines = ["# train 틀 진단 (자동 생성 — 새 학습 없음)", "",
             "규칙: `configs/posthoc.yaml` [confirm_cost_experiment.train_diagnostic] (실행 전 커밋).",
             "RL은 train 가구에서 학습했으므로 train 평가는 RL에 유리하다.", "",
             "| 재확인 비용 | 튜닝한 규칙 train | RL train | 차이 [가구 bootstrap] | 읽기 | 튜닝한 규칙 val | RL val | 못 읽을 때만 중형 train | 다시 묻기만 train |",
             "|---|---|---|---|---|---|---|---|---|"]
    reading = {"rl_below_rule": "train에서도 규칙보다 낮음 (학습 문제 쪽)",
               "rl_at_least_rule": "train에서는 규칙 이상 (틀 이동 쪽)"}
    for lv in order:
        t = json.loads((OUT / f"train_diag_{lv}.json").read_text())
        v = json.loads((OUT / f"result_{lv}.json").read_text())["returns"]
        g = t["gap_vs_rule_tuned"]
        r = t["returns"]
        lines.append(f"| {lv} | {r['rule_tuned']:+.3f} | {r['rl_mean']:+.3f} | {g['mean']:+.3f} "
                     f"[{g['ci95_household'][0]:+.3f}, {g['ci95_household'][1]:+.3f}] | {reading[t['reading']]} | "
                     f"{v['rule_tuned']:+.3f} | {v['rl_mean']:+.3f} | {r['rule_medium_only']:+.3f} | "
                     f"{r['rule_confirm_only']:+.3f} |")
    Path("docs/confirm_cost_train_diagnostic.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


LABELS = {"rl_wins": "RL 우세", "rule_wins": "규칙 우세", "unclear": "우열 불명"}


def convergence(level: float, tolerance: float) -> dict:
    """수준별 5 seed 평균 val 보상의 150k → 200k 스텝 변화. tolerance보다 크게 오르면 미수렴 가능."""
    by_step: dict[int, list[float]] = {150_000: [], 200_000: []}
    for i in range(len(RL_RUNS)):
        with (RUNS / f"cc{level}_s{i}" / "log.jsonl").open() as f:
            for row in map(json.loads, f):
                if row["step"] in by_step:
                    by_step[row["step"]].append(row["val"]["return"])
    delta = float(np.mean(by_step[200_000]) - np.mean(by_step[150_000]))
    return {"delta": delta, "flag": delta > tolerance}


def report() -> None:
    sp = spec()
    realistic, stress = sp["levels"]["realistic"], sp["levels"]["stress"]
    res = {lv: json.loads((OUT / f"result_{lv}.json").read_text()) for lv in realistic + stress}
    labels = [res[lv]["verdict"]["label"] for lv in realistic]
    order = realistic + stress
    conv = {lv: convergence(lv, sp["amendment"]["convergence"]["tolerance"]) for lv in order}
    untuned = "RL은 수준별로 재튜닝하지 않은 조건이다 (0.04에서 정한 하이퍼파라미터, 20만 스텝)"

    def supported(lv: float) -> bool:  # 인접 수준에서 차이가 같은 방향인가
        i = order.index(lv)
        return any(res[order[j]]["gap"] > 0 for j in (i - 1, i + 1) if 0 <= j < len(order))

    wins = [lv for lv in realistic if res[lv]["verdict"]["label"] == "rl_wins"]
    backed = [lv for lv in wins if supported(lv)]
    if backed:
        overall = (f"재확인 비용 {', '.join(map(str, backed))}에서 RL이 튜닝한 규칙보다 높았고, "
                   "인접 수준에서도 차이가 같은 방향이었다")
    elif wins:
        overall = (f"재확인 비용 {', '.join(map(str, wins))}에서만 RL이 높았다 — 인접 수준의 차이가 "
                   "같은 방향이 아니어서 고립된 한 점, 탐색적 신호로만 읽는다")
    elif all(x == "rule_wins" for x in labels):
        overall = f"재확인 비용을 바꿔도 튜닝한 규칙으로 충분했다 — 단, {untuned}"
    else:
        overall = f"수준에 따라 우열이 갈리거나 불명 — {untuned}"
    flagged = [str(lv) for lv in realistic if conv[lv]["flag"]]
    if flagged:
        overall += f". 수준 {', '.join(flagged)}은(는) RL 학습이 20만 스텝에서 수렴하지 않았을 수 있다"
    overall += " (val 탐색, 이 틀 집합)"
    lines = ["# 재확인 비용 실험 (자동 생성 — val 탐색, test 미사용)", "",
             "규칙: `configs/posthoc.yaml` [confirm_cost_experiment] (실행 전 커밋).", "",
             f"**전체 판정: {overall}**", "", f"사전 예측: {sp['prediction']}", "",
             "| 재확인 비용 | 이탈 확률 환산 | 튜닝한 규칙 | 규칙 보상 | RL 보상 (5 seed) | 차이 [가구 bootstrap] | 틀별 (우세/동률/열세) | 판정 | RL 수렴 (150k→200k) |",
             "|---|---|---|---|---|---|---|---|---|"]
    for lv in realistic + stress:
        r, v = res[lv], res[lv]["verdict"]
        rule = r["rule"]
        desc = "보강 없음" if not rule["steps"] else (
            f"tau {rule['tau']}, {' → '.join(rule['steps'])}"
            + (f", 상한 {rule['max_reasks']}" if "confirm" in rule["steps"] else "")
            + (", 후보 인식" if rule["candidate_aware"] else ""))
        ci = r["gap_ci95_household"]
        tag = " (스트레스)" if lv in stress else ""
        lines.append(f"| {lv}{tag} | {lv / 2.5:.1%} | {desc} | {r['returns']['rule_tuned']:+.3f} | "
                     f"{r['returns']['rl_mean']:+.3f} | {r['gap']:+.3f} [{ci[0]:+.3f}, {ci[1]:+.3f}] | "
                     f"{v['win']}/{v['tie']}/{v['loss']} | **{LABELS[v['label']]}** | "
                     f"{conv[lv]['delta']:+.3f}{' ⚠ 미수렴 가능' if conv[lv]['flag'] else ''} |")
    lines += ["", "가구 bootstrap 구간은 틀 변동을 담지 못하므로 하한으로만 읽는다. 스트레스 수준은 결론에 쓰지 않는다.",
              "", "## 수준별 행동 (에피소드당 평균)", "",
              "| 재확인 비용 | 정책 | 질문 | 재확인 | LLM 해석 비용 |", "|---|---|---|---|---|"]
    for lv in realistic + stress:
        for g, name in (("rule_tuned", "튜닝한 규칙"), ("rl", "RL")):
            b = res[lv]["behavior"][g]
            lines.append(f"| {lv} | {name} | {b['asks']:.2f} | {b['confirms']:.2f} | {b['parse_cost']:.3f} |")
    lines += ["", "## 참고: 0.04에서 고른 규칙(재확인만)을 그대로 두면", "",
              "| 재확인 비용 | 고정 규칙 보상 | 수준별 튜닝 규칙 보상 |", "|---|---|---|"]
    lines += [f"| {lv} | {res[lv]['returns']['rule_confirm_only']:+.3f} | {res[lv]['returns']['rule_tuned']:+.3f} |"
              for lv in realistic + stress]
    OUT_MD.write_text("\n".join(lines) + "\n")
    (OUT / "summary.json").write_text(json.dumps({"overall": overall, "levels": res, "convergence": conv},
                                                 ensure_ascii=False, indent=2))
    print("\n".join(lines[:10 + len(order)]))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["tune", "evaluate", "report", "diagnose", "diagnose-report",
                                         "express"])
    ap.add_argument("--level", type=float)
    args = ap.parse_args()
    if args.command == "report":
        report()
    elif args.command == "diagnose":
        diagnose(args.level)
    elif args.command == "diagnose-report":
        diagnose_report()
    elif args.command == "express":
        express(args.level)
    elif args.command == "tune":
        tune(args.level)
    else:
        evaluate(args.level)


if __name__ == "__main__":
    main()

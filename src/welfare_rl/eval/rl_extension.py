"""RL 확장 실험 평가 — configs/posthoc.yaml [rl_extension] (val 탐색, test 미사용).

    uv run python -m welfare_rl.eval.rl_extension evaluate    # val 보고용 2,000 + train 진단용 2,000
    uv run python -m welfare_rl.eval.rl_extension report      # docs/rl_extension.md

변형(D1·D2·X1·A1·A2, 각 5 seed, 마지막 체크포인트)을 튜닝한 규칙, 교사 정책(macro_reask), 기존 DQN과 비교한다.
판정은 confirm_cost의 level_verdict 규칙(가구 bootstrap 95% 구간 + 판정 대상 틀의 2/3)을 그대로 쓴다.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from welfare_rl.agents import a2c, dqn
from welfare_rl.agents.baselines import make_cascade
from welfare_rl.agents.dqn import RUNS
from welfare_rl.agents.macro import make_macro_reask
from welfare_rl.env.welfare_env import EnvData, WelfareEnv
from welfare_rl.eval.cascade_tune import SEED, N, boot_ci, val_report_set
from welfare_rl.eval.confirm_cost import env_config, level_verdict
from welfare_rl.eval.episodes import episode_table, template_map
from welfare_rl.eval.template_analysis import analyze
from welfare_rl.guardrails.core import GuardrailReport, load_config

OUT = Path("runs/eval/rl_extension")
OUT_MD = Path("docs/rl_extension.md")
LEVEL = 0.04
SEEDS = range(5)
VARIANTS = {
    "dqn_base": ("cc0.04", dqn.load_policy, "기존 DQN"),
    "D1": ("ext_d1", dqn.load_policy, "DQN + 시연 버퍼"),
    "D2": ("ext_d2", dqn.load_policy, "DQN + 시연 사전학습 + 마진 손실"),
    "X1": ("ext_x1", dqn.load_policy, "DQN, 탐색 일정 변경"),
    "A1": ("ext_a1", a2c.load_policy, "Actor-Critic"),
    "A2": ("ext_a2", a2c.load_policy, "Actor-Critic + 행동 복제 초기화"),
}
COMPARATORS = ["rule", "macro_reask"]


def runs(v: str) -> list[str]:
    return [f"{v}_s{s}" for s in SEEDS]


def policies() -> dict:
    pol = {"rule": make_cascade(0.3, ("confirm",), False, 2), "macro_reask": make_macro_reask(0.3)}
    for v, (prefix, loader, _) in VARIANTS.items():
        for s in SEEDS:
            path = RUNS / f"{prefix}_s{s}" / "last.pt"
            if path.exists():
                pol[f"{v}_s{s}"] = loader(path)
    return pol


def evaluate() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    report = GuardrailReport("agent", load_config()["agent"])
    pol = policies()
    present = [v for v in VARIANTS if all(r in pol for r in runs(v))]
    result = {"level": LEVEL, "variants": present}
    for split in ("val", "train"):
        data = EnvData(split)
        env = WelfareEnv(env_config(LEVEL, split), data)
        if split == "val":
            hh, seeds = val_report_set(len(data.truth))
        else:
            rng = np.random.default_rng(SEED + 1)
            hh = rng.choice(len(data.truth), size=N, replace=False)
            seeds = rng.integers(1 << 31, size=N)
        df = episode_table(env, pol, hh, seeds, report, template_map())
        df.to_parquet(OUT / f"episodes_{split}.parquet", index=False)
        result[split] = summarize(df, present)
        for v in ["rule", "macro_reask", *present]:
            print(f"[{split}] {v:<12} {result[split]['returns'][v]:+.3f}", flush=True)
    (OUT / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))


def summarize(df: pd.DataFrame, present: list[str]) -> dict:
    wide = df.pivot(index="household", columns="policy", values="return")
    means = df.groupby("policy")["return"].mean()
    grp = df.assign(grp=df["policy"].str.replace(r"_s\d$", "", regex=True)).groupby("grp")
    beh = grp[["asks", "confirms", "parse_cost"]].mean()
    cnt = grp[["tp", "fp", "fn"]].sum()
    beh["f1"] = 2 * cnt["tp"] / (2 * cnt["tp"] + cnt["fp"] + cnt["fn"])
    out = {"returns": {c: float(means[c]) for c in COMPARATORS}, "by_seed": {}, "vs": {},
           "behavior": {g: {k: round(float(x), 3) for k, x in row.items()} for g, row in beh.iterrows()}}
    for v in present:
        r = runs(v)
        out["returns"][v] = float(means[r].mean())
        out["by_seed"][v] = [float(means[x]) for x in r]
        per_hh = wide[r].mean(axis=1)
        out["vs"][v] = {}
        for c in COMPARATORS:
            gap = (per_hh - wide[c]).to_numpy()
            ci = boot_ci(gap, np.random.default_rng(0))
            tmpl = analyze(df[df["policy"].isin([*r, c])], r, [c])
            rows = [x for rows in tmpl["comparators"][c]["by_template"].values() for x in rows]
            out["vs"][v][c] = {"gap": float(gap.mean()), "ci95": ci, "verdict": level_verdict(ci, rows)}
        if v != "dqn_base" and "dqn_base" in present:
            gap = (per_hh - wide[runs("dqn_base")].mean(axis=1)).to_numpy()
            out["vs"][v]["dqn_base"] = {"gap": float(gap.mean()), "ci95": boot_ci(gap, np.random.default_rng(0))}
    return out


def followup() -> None:
    """A1 추가 검증 (a1_followup): 0.04는 10 seed, 0.1·0.2는 5 seed. 수준별로 튜닝한 규칙·기존 DQN과 비교."""
    report = GuardrailReport("agent", load_config()["agent"])
    data = EnvData("val")
    hh, seeds = val_report_set(len(data.truth))
    out = {}
    for level, names in ((0.04, [f"ext_a1_s{s}" for s in range(10)]),
                         (0.1, [f"ext_a1_cc0.1_s{s}" for s in SEEDS]),
                         (0.2, [f"ext_a1_cc0.2_s{s}" for s in SEEDS])):
        best = json.loads((Path("runs/eval/confirm_cost") / f"tune_{level}.json").read_text())["best"]
        pol = {"rule": make_cascade(best["tau"], tuple(best["steps"]), best["candidate_aware"], best["max_reasks"])}
        pol["rule_medium"] = make_cascade(0.3, ("medium",), False, 2)   # 0.2에서 val이 가장 좋았던 규칙 (참고)
        a1 = [f"A1_s{i}" for i in range(len(names))]
        pol |= {k: a2c.load_policy(RUNS / n / "last.pt") for k, n in zip(a1, names)}
        base = [f"dqn_s{s}" for s in SEEDS]
        pol |= {k: dqn.load_policy(RUNS / f"cc{level}_s{s}" / "last.pt") for s, k in zip(SEEDS, base)}
        df = episode_table(WelfareEnv(env_config(level, "val"), data), pol, hh, seeds, report, template_map())
        df.to_parquet(OUT / f"followup_{level}.parquet", index=False)
        wide = df.pivot(index="household", columns="policy", values="return")
        means = df.groupby("policy")["return"].mean()
        gap = (wide[a1].mean(axis=1) - wide["rule"]).to_numpy()
        ci = boot_ci(gap, np.random.default_rng(0))
        tmpl = analyze(df[df["policy"].isin([*a1, "rule"])], a1, ["rule"])
        rows = [x for rows in tmpl["comparators"]["rule"]["by_template"].values() for x in rows]
        out[str(level)] = {"rule": float(means["rule"]), "rule_setting": best, "a1": float(means[a1].mean()),
                           "a1_by_seed": [float(means[x]) for x in a1], "dqn": float(means[base].mean()),
                           "gap_vs_rule": float(gap.mean()), "ci95": ci,
                           "rule_medium": float(means["rule_medium"]),
                           "gap_vs_rule_medium": float((wide[a1].mean(axis=1) - wide["rule_medium"]).mean()), "verdict": level_verdict(ci, rows),
                           "seeds_at_least_rule": int(sum(means[x] >= means["rule"] for x in a1))}
        print(f"[{level}] 규칙 {means['rule']:+.3f} / A1 {means[a1].mean():+.3f} / DQN {means[base].mean():+.3f} / "
              f"gap {gap.mean():+.3f} [{ci[0]:+.3f}, {ci[1]:+.3f}] {out[str(level)]['verdict']}", flush=True)
    (OUT / "followup.json").write_text(json.dumps(out, ensure_ascii=False, indent=2))


def reading(vs: dict) -> str:
    t, r = vs["macro_reask"], vs["rule"]
    if r["verdict"]["label"] == "rl_wins":
        return "규칙보다 우세 (beats_rule)"
    if t["verdict"]["label"] == "rl_wins":
        return "교사보다 우세 (improves)"
    if t["ci95"][0] >= -0.02:
        return "교사 수준 회복 (fixed)"
    return "고쳐지지 않음 (not_fixed)"


def report() -> None:
    res = json.loads((OUT / "result.json").read_text())
    f = lambda x: f"{x:+.3f}".replace("-", "−")
    ci = lambda d: f"{f(d['gap'])} [{f(d['ci95'][0])}, {f(d['ci95'][1])}]"
    tv = lambda d: f"{d['verdict']['win']}/{d['verdict']['tie']}/{d['verdict']['loss']}"
    L = ["# RL 확장 실험 결과 (val 탐색 — 확증 아님)", "",
         "자동 생성: `uv run python -m welfare_rl.eval.rl_extension report`. 규칙은 `configs/posthoc.yaml`의 `rl_extension`.",
         "설정: 매크로 6행동, 이관 금지, 재확인 비용 0.04, 20만 스텝, 5 seed, 마지막 체크포인트.", ""]
    for split, title in (("val", "val 보고용 2,000가구"), ("train", "train 진단용 2,000가구")):
        s = res[split]
        L += [f"## {title}", "",
              f"튜닝한 규칙 {f(s['returns']['rule'])} · 교사 정책(macro_reask) {f(s['returns']['macro_reask'])}", "",
              "| 변형 | 보상 (5 seed 평균) | seed별 | vs 교사 [가구 bootstrap] | 틀별 (우세/동률/열세) | vs 규칙 | 틀별 | vs 기존 DQN | 읽기 |",
              "|---|---|---|---|---|---|---|---|---|"]
        for v in res["variants"]:
            vs = s["vs"][v]
            base = ci(vs["dqn_base"]) if "dqn_base" in vs else "—"
            L.append(f"| {v} ({VARIANTS[v][2]}) | {f(s['returns'][v])} | "
                     f"{', '.join(f(x) for x in s['by_seed'][v])} | {ci(vs['macro_reask'])} | {tv(vs['macro_reask'])} | "
                     f"{ci(vs['rule'])} | {tv(vs['rule'])} | {base} | {reading(vs)} |")
        L += ["", "행동 (에피소드당 평균)", "", "| 정책 | 질문 | 다시 묻기 | 해석 비용 | F1 |", "|---|---|---|---|---|"]
        for g, b in s["behavior"].items():
            L.append(f"| {g} | {b['asks']} | {b['confirms']} | {b['parse_cost']} | {b['f1']} |")
        L.append("")
    fu_path = OUT / "followup.json"
    if fu_path.exists():
        fu = json.loads(fu_path.read_text())
        L += ["## Actor-Critic 추가 검증 (사후 추가 — a1_followup)", "",
              "| 재확인 비용 | seed 수 | Actor-Critic | 튜닝한 규칙 | 기존 DQN | 규칙 대비 [가구 bootstrap] | 틀별 (우세/동률/열세) | 판정 | 규칙 이상인 seed | 참고: 중형 LLM 규칙 |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for lv, d in fu.items():
            v = d["verdict"]
            L.append(f"| {lv} | {len(d['a1_by_seed'])} | {f(d['a1'])} | {f(d['rule'])} | {f(d['dqn'])} | "
                     f"{f(d['gap_vs_rule'])} [{f(d['ci95'][0])}, {f(d['ci95'][1])}] | {v['win']}/{v['tie']}/{v['loss']} | "
                     f"{v['label']} | {d['seeds_at_least_rule']}/{len(d['a1_by_seed'])} | {f(d['rule_medium'])} |")
        L += ["", ("- 0.2에서 튜닝한 규칙은 train에서 근소한 차이로 뽑힌 뒤 val에서 나빴던 규칙이다. val에서 가장 좋았던 규칙"
              "(못 읽을 때만 중형 LLM)과 비교하면 Actor-Critic은 동률에 가깝다."), ""]
    ladder = Path("runs/s1/ladder.json")
    if ladder.exists():
        ld = json.loads(ladder.read_text())
        names = {"mc": "MC 제어", "sarsa": "Sarsa", "q": "Q-learning", "dyna": "Dyna-Q (계획 5회)"}
        L += ["## 축소판 알고리즘 사다리", "",
              (f"DP 최적값 {ld['v_star']:.4f} (도달 가능한 상태 {ld['states']}개). "
              f"가치 반복 {ld['value_iteration']['sweeps']}회 갱신, 정책 반복 개선 {ld['policy_iteration']['improvements']}회 "
              f"(평가 갱신 {ld['policy_iteration']['eval_sweeps']}회) — 둘 다 최적값과 일치."), "",
              "| 방법 | " + " | ".join(f"{r['episodes']:,} 에피소드" for r in ld["sampled"]["q"]) + " |",
              "|---|" + "---|" * len(ld["sampled"]["q"])]
        for k, rows in ld["sampled"].items():
            L.append(f"| {names[k]} | " + " | ".join(f"{r['mean']:.4f} (갭 {r['gap_rel']:.1%})" for r in rows) + " |")
        L.append("")
    L += ["## 예측과 실제", "",
          "| 예측 (실행 전 작성) | 실제 |", "|---|---|",
          "| D2·A2는 교사 수준을 회복하되 넘지는 못한다 | D2는 회복 (교사보다 +0.021). A2는 seed 하나가 무너져 불안정 |",
          "| D1은 기존 DQN보다 나아지나 교사에는 못 미친다 | 맞음 |",
          "| X1은 기존 DQN과 차이가 없다 | 맞음 |",
          "| A1은 기존 DQN 이하다 | **틀림** — A1이 가장 높았다 |",
          "| 어느 변형도 튜닝한 규칙에 rl_wins는 아니다 | 0.04에서는 맞음 (A1은 가구 구간으로는 규칙보다 높으나 틀 기준 미달) |",
          "| Dyna-Q가 같은 에피소드 수에서 가장 빠르다 | **틀림** — 가장 느렸다 |", "",
          "## 읽을 때의 단서", "",
          "- 모두 val 탐색이다. test는 잠겨 있어 쓰지 않았다.",
          "- 이 실험들은 기존 결과를 본 뒤에 설계했고, 규칙은 실행 전에 설정 파일에 적었으나 커밋하지 않아 선후 증거는 파일 시각뿐이다.",
          "- A1은 본 학습 전에 seed 0으로 4만 스텝 예비 실행을 했다 (val 로그가 출력됨). 그 뒤 설정은 바꾸지 않았다.",
          "- A2의 행동 복제에는 라벨 스무딩 0.1을 썼다 (미세조정에서 탐색이 가능하도록, 본 학습 전에 정함).", ""]
    OUT_MD.write_text("\n".join(L) + "\n")
    print(f"written {OUT_MD}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["evaluate", "report", "followup"])
    {"evaluate": evaluate, "report": report, "followup": followup}[ap.parse_args().cmd]()


if __name__ == "__main__":
    main()

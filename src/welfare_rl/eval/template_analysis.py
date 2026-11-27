"""답변 틀 단위 분석 — configs/posthoc.yaml [template_report] 규칙을 에피소드 표에 적용한다.

    uv run python -m welfare_rl.eval.template_analysis --table runs/eval/test_replay/episodes.parquet \\
        --label test --out docs/template_analysis_test.md

틀이 10개 미만이라 틀 단위 신뢰구간은 내지 않는다. 틀마다 seed별 차이의 t-구간으로
우세·동률·열세를 판정하고, 개수와 범위만 보고한다.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from welfare_rl.eval.episodes import AUTO, NOT_ASKED
from welfare_rl.eval.final import T975

POSTHOC = Path("configs/posthoc.yaml")
FRAME_NAMES = {"normal": "일반", "off": "엉뚱한 답", "evasive": "회피"}


def rule() -> dict:
    return yaml.safe_load(POSTHOC.read_text())["template_report"]


def judge(diffs: list[float]) -> tuple[str, float, float]:
    """seed별 차이 → (판정, 평균, 95% t-구간 반폭)."""
    d = np.asarray(diffs, float)
    half = T975[len(d) - 1] * d.std(ddof=1) / np.sqrt(len(d)) if len(d) > 1 else float("inf")
    mean = float(d.mean())
    verdict = "우세" if mean - half > 0 else ("열세" if mean + half < 0 else "동률")
    return verdict, mean, float(half)


def compare_groups(df: pd.DataFrame, col: str, rl_runs: list[str], comp: str, min_n: int) -> list[dict]:
    stats = df.groupby(["policy", col])["return"].agg(["mean", "size"])
    out = []
    for key in sorted(df.loc[df["policy"] == comp, col].dropna().unique()):
        if key in (AUTO, NOT_ASKED):
            continue
        c_mean, c_n = stats.loc[(comp, key)]
        cells = [stats.loc[(r, key)] if (r, key) in stats.index else None for r in rl_runs]
        ns = [0 if c is None else int(c["size"]) for c in cells]
        row = {"group": key, "n_comp": int(c_n), "n_rl_min": min(ns), "comp_mean": float(c_mean)}
        if c_n < min_n or min(ns) < min_n:
            row.update(verdict="표본 부족", diff=None, half=None, rl_mean=None)
        else:
            rl_means = [float(c["mean"]) for c in cells]
            verdict, mean, half = judge([m - c_mean for m in rl_means])
            row.update(verdict=verdict, diff=mean, half=half, rl_mean=float(np.mean(rl_means)))
        out.append(row)
    return out


def wording(rows: list[dict]) -> str:
    judged = [r for r in rows if r["verdict"] != "표본 부족"]
    if not judged:
        return "판정 대상 틀 없음"
    win = sum(r["verdict"] == "우세" for r in judged)
    tie = sum(r["verdict"] == "동률" for r in judged)
    loss = sum(r["verdict"] == "열세" for r in judged)
    lo, hi = min(r["diff"] for r in judged), max(r["diff"] for r in judged)
    span = f"차이 범위 {lo:+.2f} ~ {hi:+.2f}"
    if loss:
        return f"틀에 따라 갈린다 ({len(judged)}개 중 우세 {win}, 동률 {tie}, 열세 {loss}; {span})"
    if tie:
        return f"RL이 지지 않았다 ({len(judged)}개 중 우세 {win}, 동률 {tie}; {span})"
    return f"모든 틀에서 RL이 높았다 ({len(judged)}개 모두 우세; {span})"


def robustness(df: pd.DataFrame, runs: list[str], attrs: list[str], min_n: int) -> dict:
    """틀별 평균 보상의 범위(최대 − 최소). 여러 run이면 틀별 평균을 run 평균한 뒤 범위를 잰다."""
    means = []
    for a in attrs:
        col = f"tpl_{a}"
        sub = df[df["policy"].isin(runs) & ~df[col].isin([AUTO, NOT_ASKED])]
        g = sub.groupby([col, "policy"])["return"].agg(["mean", "size"]).reset_index()
        g = g[g["size"] >= min_n].groupby(col).filter(lambda x: len(x) == len(runs))
        means += list(g.groupby(col)["mean"].mean())
    if not means:
        return {"min": float("nan"), "max": float("nan"), "range": float("nan"), "n_templates": 0}
    return {"min": float(min(means)), "max": float(max(means)),
            "range": float(max(means) - min(means)), "n_templates": len(means)}


def analyze(df: pd.DataFrame, rl_runs: list[str], comparators: list[str]) -> dict:
    r = rule()
    min_n = r["min_episodes_per_cell"]
    df = df.copy()
    result = {"comparators": {}, "by_type": {}}
    for comp in comparators:
        per_attr, all_rows = {}, []
        for a in r["attributes"]:
            rows = compare_groups(df, f"tpl_{a}", rl_runs, comp, min_n)
            per_attr[a] = rows
            all_rows += rows
        result["comparators"][comp] = {"by_template": per_attr, "wording": wording(all_rows)}
        types = {}
        for a in r["attributes"]:
            col = f"frame_{a}"
            df[col] = df[f"tpl_{a}"].map(lambda k: k.split("|")[2] if k.count("|") >= 3 else k)
            types[a] = compare_groups(df, col, rl_runs, comp, min_n)
        result["by_type"][comp] = types
    result["robustness"] = {"rl": robustness(df, rl_runs, ["monthly_income", "age"], min_n)}
    for comp in comparators:
        result["robustness"][comp] = robustness(df, [comp], ["monthly_income", "age"], min_n)
    return result


def render(result: dict, label: str, note: str = "") -> str:
    lines = [f"# 답변 틀 단위 분석 — {label} (자동 생성)", "",
             ("규칙: `configs/posthoc.yaml` [template_report]. 틀이 10개 미만이라 틀 단위 신뢰구간은 내지 않는다. "
              "차이 = RL(5 seed 평균) − 비교군, ± 는 seed별 차이의 95% t-구간 반폭."), ""]
    if note:
        lines += [note, ""]
    lines += ["## 비교군별 결론", ""]
    lines += [f"- **vs {c}**: {v['wording']}" for c, v in result["comparators"].items()]
    lines += ["", "## 틀별 평균 보상의 범위 (월소득·나이 틀, 좁을수록 틀 변화에 강건)", "",
              "| 정책 | 최소 | 최대 | 범위 | 틀 수 |", "|---|---|---|---|---|"]
    lines += [f"| {k} | {v['min']:+.3f} | {v['max']:+.3f} | {v['range']:.3f} | {v['n_templates']} |"
              for k, v in result["robustness"].items()]
    for comp, v in result["comparators"].items():
        lines += ["", f"## vs {comp}: 틀별", "", "| 속성 | 틀 | 유형 | 비교군 n | RL 평균 | 비교군 평균 | 차이 | 판정 |",
                  "|---|---|---|---|---|---|---|---|"]
        for a, rows in v["by_template"].items():
            for r in rows:
                parts = r["group"].split("|")
                frame = FRAME_NAMES.get(parts[2], parts[2]) if len(parts) > 3 else "-"
                diff = "—" if r["diff"] is None else f"{r['diff']:+.3f} ± {r['half']:.3f}"
                rl = "—" if r["rl_mean"] is None else f"{r['rl_mean']:+.3f}"
                lines.append(f"| {a} | {parts[-1]} | {frame} | {r['n_comp']} | {rl} | "
                             f"{r['comp_mean']:+.3f} | {diff} | {r['verdict']} |")
        lines += ["", f"### vs {comp}: 틀 유형별", "", "| 속성 | 유형 | 비교군 n | 차이 | 판정 |", "|---|---|---|---|---|"]
        for a, rows in result["by_type"][comp].items():
            for r in rows:
                diff = "—" if r["diff"] is None else f"{r['diff']:+.3f} ± {r['half']:.3f}"
                lines.append(f"| {a} | {FRAME_NAMES.get(r['group'], r['group'])} | {r['n_comp']} | "
                             f"{diff} | {r['verdict']} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--rl", default="macro_dqn_nohandoff_s{}")
    ap.add_argument("--comparators", default=None)
    args = ap.parse_args()
    df = pd.read_parquet(args.table)
    comps = args.comparators.split(",") if args.comparators else rule()["comparators"]
    result = analyze(df, [args.rl.format(s) for s in range(5)], comps)
    Path(args.out).write_text(render(result, args.label))
    Path(args.out).with_suffix(".json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    for c, v in result["comparators"].items():
        print(f"vs {c}: {v['wording']}")
    print("틀별 평균 보상 범위:", {k: round(v["range"], 3) for k, v in result["robustness"].items()})


if __name__ == "__main__":
    main()

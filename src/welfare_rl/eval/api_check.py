"""상용 API 해석기로 전제 재검증 — configs/posthoc.yaml [api_parser_check] (사후 확인, test 미사용).

    uv run python -m welfare_rl.eval.api_check accuracy    # 해석 정확도 비교 (train·val 문장)
    uv run python -m welfare_rl.eval.api_check policy      # val 보고용 2,000가구에서 정책 평가
    uv run python -m welfare_rl.eval.api_check report      # docs/api_parser_check.md

정책 평가는 환경의 8B 해석기 자리에 Luna 출력을 넣어서 한다 (행동 공간은 그대로).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from welfare_rl.agents.baselines import greedy_medium, make_cascade
from welfare_rl.env.welfare_env import EnvConfig, EnvData, WelfareEnv, canon
from welfare_rl.eval.cascade_tune import boot_ci, val_report_set
from welfare_rl.eval.runner import run_episode
from welfare_rl.guardrails.core import GuardrailReport, load_config
from welfare_rl.parsers.evaluate import CORPUS_PATH, PARSES_PATH, judge

API_PATH = Path("data/parses/parses_api.jsonl")
OUT = Path("runs/eval/api_check")
OUT_MD = Path("docs/api_parser_check.md")
NAMES = {"rule": "규칙", "small": "로컬 1.7B", "medium": "로컬 8B", "luna": "GPT-5.6 Luna"}
COSTS = (0.01, 0.05)


def accuracy() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    corpus = pd.read_parquet(CORPUS_PATH)
    corpus = corpus[corpus["split"].isin(["train", "val"])]
    api = pd.DataFrame(map(json.loads, API_PATH.open()))
    local = pd.DataFrame(map(json.loads, PARSES_PATH.open()))
    parses = pd.concat([local, api], ignore_index=True)
    df = parses.merge(corpus, on=["answer_id", "attr"])
    covered = set(api["answer_id"])
    df = df[df["answer_id"].isin(covered)]                 # Luna가 읽은 문장에서만 비교
    df["correct"] = [judge(r) for r in df.itertuples()]
    det = df["type"].isin(["clean", "hard"])
    acc = df[det].groupby(["parser", "type"])["correct"].mean().unstack()
    ind = (df[~det].assign(confident_wrong=lambda d: ~d["unknown"] & ~d["correct"])
           .groupby("parser")[["unknown", "confident_wrong"]].mean().rename(columns={"unknown": "abstain"}))
    by_attr = df[df["type"] == "hard"].groupby(["attr", "parser"])["correct"].mean().unstack()
    lat = df.groupby("parser")["latency_ms"].mean()
    res = {"sentences": int(df["answer_id"].nunique()), "accuracy": acc.round(4).to_dict(),
           "indeterminate": ind.round(4).to_dict(), "hard_by_attr": by_attr.round(4).to_dict(),
           "latency_ms": lat.round(1).to_dict(),
           "parser_solved": bool(acc.loc["luna", "hard"] >= 0.90)}
    (OUT / "accuracy.json").write_text(json.dumps(res, ensure_ascii=False, indent=2))
    print(acc.round(3), "\n\n", ind.round(3), "\n\n", by_attr.round(2), "\n\n", lat.round(0))
    print("parser_solved:", res["parser_solved"])


def luna_data() -> EnvData:
    """val 환경 데이터에서 8B 해석기 자리에 Luna 출력을 넣는다."""
    data = EnvData("val")
    ids = set(data.text)
    n = 0
    for rec in map(json.loads, API_PATH.open()):
        if rec["answer_id"] in ids and rec["parser"] == "luna":
            key = None if rec["unknown"] or rec["value"] is None else canon(rec["attr"], rec["value"])
            data.parses[(rec["answer_id"], "medium")] = (key, rec["confidence"])
            n += 1
    missing = [a for a in ids if (a, "medium") not in data.parses]
    print(f"Luna 출력 {n}개를 8B 자리에 넣음 (val 문장 {len(ids)}개, 빠진 것 {len(missing)}개)")
    return data


def policy() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    report = GuardrailReport("agent", load_config()["agent"])
    pols = {"always": greedy_medium, "then_reask": make_cascade(0.3, ("medium", "confirm"), False, 2),
            "rule_reask": make_cascade(0.3, ("confirm",), False, 2)}
    res = {}
    for parser, data in (("luna", luna_data()), ("local8b", EnvData("val"))):
        hh, seeds = val_report_set(len(data.truth))
        for cost in COSTS:
            env = WelfareEnv(EnvConfig(split="val", c_confirm=0.04, allow_handoff=False,
                                       c_parser={"small": 0.01, "medium": cost}), data)
            rows = {name: pd.DataFrame([run_episode(env, pol, int(h), int(s), report, f"{parser}/{name}")
                                        for h, s in zip(hh, seeds)]) for name, pol in pols.items()}
            cell = {}
            for name, d in rows.items():
                cell[name] = {"return": float(d["return"].mean()),
                              "recall": float(d["tp"].sum() / (d["tp"].sum() + d["fn"].sum())),
                              "precision": float(d["tp"].sum() / max(1, d["tp"].sum() + d["fp"].sum())),
                              "confirms": float(d["confirms"].mean()), "turns": float(d["turns"].mean()),
                              "missed": float(d["fn"].mean()), "wrong": float(d["fp"].mean())}
            rng = np.random.default_rng(0)
            g1 = (rows["then_reask"]["return"] - rows["always"]["return"]).to_numpy()
            g2 = (rows["then_reask"]["return"] - rows["rule_reask"]["return"]).to_numpy()
            cell["reask_vs_always"] = {"gap": float(g1.mean()), "ci95": boot_ci(g1, rng)}
            cell["api_vs_rule"] = {"gap": float(g2.mean()), "ci95": boot_ci(g2, rng)}
            res[f"{parser}@{cost}"] = cell
            print(f"[{parser} 비용 {cost}] " + " / ".join(f"{k} {v['return']:+.3f} (찾음 {v['recall']:.0%})"
                                                      for k, v in cell.items() if "return" in v), flush=True)
    luna = [res[f"luna@{c}"] for c in COSTS]
    res["readings"] = {
        "reask_still_needed": all(c["reask_vs_always"]["ci95"][0] > 0 for c in luna),
        "api_better": all(c["api_vs_rule"]["ci95"][0] > 0 for c in luna),
    }
    (OUT / "policy.json").write_text(json.dumps(res, ensure_ascii=False, indent=2))
    print(res["readings"])


def report() -> None:
    acc = json.loads((OUT / "accuracy.json").read_text())
    pol = json.loads((OUT / "policy.json").read_text())
    f = lambda x: f"{x:+.3f}".replace("-", "−")
    p = lambda x: f"{x:.0%}"
    order = [k for k in ("rule", "small", "medium", "luna") if k in acc["accuracy"]["hard"]]
    L = ["# 상용 API 해석기로 전제 재검증 (사후 확인)", "",
         "자동 생성: `uv run python -m welfare_rl.eval.api_check report`. 규칙은 `configs/posthoc.yaml`의 `api_parser_check`.",
         (f"train·val 답변 {acc['sentences']:,}문장을 GPT-5.6 Luna로 읽혔다. 로컬 해석기와 같은 지시문·같은 검증을 썼다. "
         "Luna는 토큰 확률을 지원하지 않아 유효한 출력의 신뢰도를 1.0으로 두었다. test 문장은 쓰지 않았다."), "",
         "## 해석 정확도", "",
         "| 해석기 | 분명한 답 | 해석이 어려운 답 | 값이 없는 답에서 '판단 불가' | 값이 없는 답에서 확신한 오답 | 평균 지연 |",
         "|---|---|---|---|---|---|"]
    for k in order:
        L.append(f"| {NAMES[k]} | {p(acc['accuracy']['clean'][k])} | {p(acc['accuracy']['hard'][k])} | "
                 f"{p(acc['indeterminate']['abstain'][k])} | {p(acc['indeterminate']['confident_wrong'][k])} | "
                 f"{acc['latency_ms'][k]:.0f}ms |")
    L += ["", f"- 읽기: parser_solved = {acc['parser_solved']} (기준: Luna의 해석이 어려운 답 정확도 ≥ 90%)", "",
          "## 정책 평가 (val 보고용 2,000가구, 재확인 비용 0.04)", "",
          "| 해석기 | 해석 비용 | 항상 그 해석기로 읽기 | 못 읽으면 다시 묻기까지 | 규칙만 + 다시 묻기 | 다시 묻기의 효과 [가구 bootstrap] | 해석기를 쓰는 효과 |",
          "|---|---|---|---|---|---|---|"]
    for key, cell in pol.items():
        if "@" not in key:
            continue
        parser, cost = key.split("@")
        g = lambda d: f"{f(d['gap'])} [{f(d['ci95'][0])}, {f(d['ci95'][1])}]"
        c = lambda d: f"{f(d['return'])} (찾음 {p(d['recall'])})"
        L.append(f"| {'GPT-5.6 Luna' if parser == 'luna' else '로컬 8B'} | {cost} | {c(cell['always'])} | "
                 f"{c(cell['then_reask'])} | {c(cell['rule_reask'])} | {g(cell['reask_vs_always'])} | {g(cell['api_vs_rule'])} |")
    r = pol["readings"]
    L += ["", f"- 읽기: reask_still_needed = {r['reask_still_needed']}, api_better = {r['api_better']}",
          "- '찾음'은 받을 수 있는 지원 중 추천에 포함된 비율이다.",
          "- 새 학습은 없다. 기존 환경에서 학습한 Actor-Critic(val −0.078, 찾음 92%)은 로컬 해석기 환경의 값이라 직접 비교할 수 없다.", ""]
    OUT_MD.write_text("\n".join(L) + "\n")
    print(OUT_MD.read_text())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["accuracy", "policy", "report"])
    {"accuracy": accuracy, "policy": policy, "report": report}[ap.parse_args().cmd]()


if __name__ == "__main__":
    main()

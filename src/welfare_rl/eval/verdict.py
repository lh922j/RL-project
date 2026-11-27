"""사전 등록 가설(configs/hypotheses.yaml)을 저장된 결과물에 기계적으로 적용해 판정한다.

    uv run python -m welfare_rl.eval.verdict

새로 평가하지 않는다 (test 잠금과 무관). 입력: 가구 풀·규칙, 해석기 평가, S1 결과, DQN 학습 로그(val),
test 에피소드 기록. 출력: docs/verdict.md (자동 생성), runs/eval/verdict.json

통계: 가구 단위 쌍체 bootstrap. RL은 가구별로 5 seed 평균을 낸 뒤 baseline과의 차이를 구하고,
가구를 복원 추출(B회)해 평균 차이의 분포를 만든다. 단측 p = P(차이 ≤ 0). 다중비교는 Holm.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from welfare_rl.rules.model import evaluate

HYP_PATH = Path("configs/hypotheses.yaml")
TEST = Path("runs/eval/test")
OUT_MD = Path("docs/verdict.md")
OUT_JSON = Path("runs/eval/verdict.json")
B = 5000
STATUS = {"pass": "통과", "fail": "미달", "not_run": "미실행", "no_criterion": "기준 없음",
          "deviated": "판정 불가 (설계 이탈)"}


def mean_eligible() -> float:
    with Path("data/services/services.jsonl").open() as f:
        services = [s for s in map(json.loads, f) if s["status"] != "excluded"]
    pool = pd.read_parquet("data/households/pool.parquet")
    return float(np.column_stack([evaluate(s["rule"], pool) for s in services]).sum(1).mean())


def best_val(pattern: str, seeds) -> list[float]:
    out = []
    for s in seeds:
        rows = [json.loads(x) for x in (Path("runs/dqn") / pattern.format(s) / "log.jsonl").open()]
        out.append(max(r["val"]["return"] for r in rows))
    return out


def episodes(name: str) -> pd.Series:
    rows = [json.loads(x) for x in (TEST / f"{name}.jsonl").open()]
    return pd.Series({r["household"]: r["return"] for r in rows})


def paired_bootstrap(rl: list[str], base: str, rng: np.random.Generator) -> dict:
    b = episodes(base)
    r = pd.concat([episodes(n) for n in rl], axis=1).mean(axis=1)   # 가구별 seed 평균
    d = (r - b.reindex(r.index)).to_numpy()
    idx = rng.integers(0, len(d), (B, len(d)))
    boot = d[idx].mean(1)
    return {"diff": float(d.mean()), "ci95": [float(np.percentile(boot, 2.5)),
                                              float(np.percentile(boot, 97.5))],
            "p_one_sided": float(max((boot <= 0).mean(), 1 / B)), "n": len(d)}


def holm(pvals: dict[str, float], alpha: float) -> dict[str, bool]:
    order = sorted(pvals, key=pvals.get)
    reject, still = {}, True
    for i, k in enumerate(order):
        still = still and pvals[k] <= alpha / (len(order) - i)
        reject[k] = still
    return reject


def main() -> None:
    H = yaml.safe_load(HYP_PATH.read_text())
    final = json.loads((TEST / "final.json").read_text())
    pol = final["policies"]
    s1 = json.loads(Path("runs/s1/result.json").read_text())
    gate = json.loads(Path("data/parses/eval.json").read_text())["gate"]
    rng = np.random.default_rng(0)

    # RL 대표 변형: val만으로 선택
    sel = H["rl_selection"]
    val_scores = {k: best_val(p, sel["seeds"]) for k, p in sel["candidates"].items()}
    rl_key = max(val_scores, key=lambda k: np.mean(val_scores[k]))
    rl_names = [f"{rl_key}_s{s}" for s in sel["seeds"]]
    rl_agg = final["seed_aggregate"][rl_key]
    delta = 2 * float(np.std(val_scores[rl_key], ddof=1))

    results = []
    for h in H["hypotheses"]:
        r = {"id": h["id"], "title": h["title"], "source": h["source"],
             "written_after_results": h.get("written_after_results", False),
             "deviations": h.get("deviations", [])}
        kind = h["kind"]
        if kind == "range":
            v = mean_eligible()
            r.update(value=round(v, 3), status="pass" if h["range"][0] <= v <= h["range"][1] else "fail",
                     detail=f"평균 {v:.2f} (기준 {h['range'][0]}~{h['range'][1]})")
        elif kind == "all_at_least":
            got = {k: gate[k] for k in h["metrics"]}
            ok = all(got[k] >= t for k, t in h["metrics"].items())
            r.update(value=got, status="pass" if ok else "fail",
                     detail=", ".join(f"{k} {got[k]:+.3f} (≥{t})" for k, t in h["metrics"].items()))
        elif kind == "no_criterion":
            gap = (s1["v_star"] - s1["q_learning"][-1]["value"]) / abs(s1["v_star"])
            r.update(value=round(gap, 4), status="no_criterion",
                     detail=f"DP 대비 갭 {gap:.1%} (사전 수치 기준 없음)")
        elif kind == "cost_at_f1":
            checks = []
            for c in h["comparators"]:
                f1_ok = rl_agg["f1"]["mean"] >= pol[c]["f1"]
                cost_ok = rl_agg["parse_cost"]["mean"] <= pol[c]["parse_cost"] - delta
                checks.append(f"vs {c}: F1 {rl_agg['f1']['mean']:.3f}≥{pol[c]['f1']:.3f} {'O' if f1_ok else 'X'}, "
                              f"비용 {rl_agg['parse_cost']['mean']:.3f}≤{pol[c]['parse_cost']:.3f}−δ {'O' if cost_ok else 'X'}")
                r.setdefault("_ok", []).append(f1_ok and cost_ok)
            robust = all(rl_agg["parse_cost"]["mean"] > pol[c]["parse_cost"] for c in h["comparators"])
            r.update(status="pass" if all(r.pop("_ok")) else "fail", delta=delta,
                     detail=f"δ={delta:.3f} (사후 산정). " + " / ".join(checks)
                     + (" — δ=0이어도 RL 비용이 더 커서 δ와 무관하게 미달" if robust else ""))
        elif kind == "paired_superiority":
            tests = {c: paired_bootstrap(rl_names, c, rng) for c in h["comparators"]}
            if h.get("correction") == "holm":
                rej = holm({c: t["p_one_sided"] for c, t in tests.items()}, h["alpha"])
            else:
                rej = {c: t["p_one_sided"] <= h["alpha"] for c, t in tests.items()}
            r.update(status="pass" if all(rej.values()) else "fail", tests=tests,
                     detail=" / ".join(f"vs {c}: {t['diff']:+.3f} [{t['ci95'][0]:+.3f}, {t['ci95'][1]:+.3f}] "
                                       f"p={t['p_one_sided']:.4f}{' ✓' if rej[c] else ' ✗'}"
                                       for c, t in tests.items()))
        elif kind == "deviated":
            gap = (s1["v_star"] - s1["v_greedy_1step"]) / abs(s1["v_star"])
            r.update(value=gap, status="deviated",
                     detail=f"측정값: DP {s1['v_star']:.6f} vs greedy {s1['v_greedy_1step']:.6f}, "
                            f"상대 갭 {gap:.2e}")
        else:
            r.update(status="not_run", detail="실행하지 않음")
        results.append(r)

    proto = []
    for p in H["protocol"]:
        if p["check"] == "lock_exists":
            ok, d = (TEST / "LOCK").exists(), (TEST / "LOCK").read_text().strip()
        elif p["check"] == "test_households_at_least":
            n = final["n_households"]
            ok, d = n >= p["value"], f"{n}가구"
        elif p["check"] == "seeds_at_least":
            ok, d = len(sel["seeds"]) >= p["value"], f"{len(sel['seeds'])} seed"
        else:
            ok, d = None, "실행하지 않음"
        proto.append({"id": p["id"], "rule": p["rule"],
                      "status": "not_run" if ok is None else ("pass" if ok else "fail"), "detail": d})

    out = {"rl_selection": {"chosen": rl_key, "val_best_by_seed": val_scores},
           "hypotheses": results, "protocol": proto}
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=float))

    lines = ["# 판정 결과 (자동 생성 — 직접 수정하지 말 것)", "",
             ("`uv run python -m welfare_rl.eval.verdict`가 `configs/hypotheses.yaml`의 사전 등록 기준을 "
              "저장된 결과물에 기계적으로 적용한 결과다."), "",
             f"**RL 대표 변형 (val만으로 선택)**: `{rl_key}` — seed별 val 최고 보상 평균 "
             + ", ".join(f"{k} {np.mean(v):+.3f}" for k, v in val_scores.items()), "",
             "## 가설", "", "| ID | 가설 | 판정 | 근거 수치 | 사전 기준 출처 | 비고 |", "|---|---|---|---|---|---|"]
    for r in results:
        notes = []
        if r["written_after_results"]:
            notes.append("판정 규칙의 일부가 결과 후 작성됨")
        notes += r["deviations"]
        lines.append(f"| {r['id']} | {r['title']} | **{STATUS[r['status']]}** | {r['detail']} | "
                     f"{r['source']} | {'; '.join(notes)} |")
    lines += ["", "## 프로토콜 준수", "", "| 항목 | 규칙 | 판정 | 실제 |", "|---|---|---|---|"]
    lines += [f"| {p['id']} | {p['rule']} | **{STATUS[p['status']]}** | {p['detail']} |" for p in proto]
    gng_failed = [r["id"] for r in results if r["id"].startswith("GNG") and r["status"] == "fail"]
    if gng_failed:
        lines += ["", (f"> **사전 규칙 위반 기록**: {', '.join(gng_failed)} 미달 시 사전 규칙은 'A'안 전환'이었다. "
                       "실제로는 전환하지 않고 진행했다. 이후의 모든 결과는 이 이탈 위에서 얻어졌다.")]
    OUT_MD.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()

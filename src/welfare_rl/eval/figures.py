"""보고서용 그림 생성 → docs/figures/*.png

    uv run python -m welfare_rl.eval.figures

색: 기본 범주 팔레트 1~3번 슬롯(파랑·주황·청록)만 쓴다. 검증 스크립트로 all-pairs CVD를 통과했고,
청록은 밝은 배경 대비 3:1 미만이라 직접 라벨을 함께 붙인다. 참고선(기준·상한)은 회색 점선.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

OUT = Path("docs/figures")
SERIES = ["#2a78d6", "#eb6834", "#1baf7a"]
INK, INK_2, MUTED, GRID, SURFACE = "#0b0b0b", "#52514e", "#8a8984", "#e4e3df", "#fcfcfb"

plt.rcParams.update({
    "font.family": "AppleGothic", "axes.unicode_minus": False, "font.size": 10,
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "axes.edgecolor": GRID, "axes.labelcolor": INK_2, "xtick.color": INK_2, "ytick.color": INK_2,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "axes.spines.top": False, "axes.spines.right": False, "lines.linewidth": 2,
    "legend.frameon": False, "axes.titlesize": 12, "axes.titleweight": "bold",
    "axes.titlecolor": INK, "axes.titlelocation": "left",
})


def read_log(name: str) -> tuple[np.ndarray, np.ndarray]:
    rows = [json.loads(x) for x in (Path("runs/dqn") / name / "log.jsonl").open()]
    return np.array([r["step"] for r in rows]), np.array([r["val"]["return"] for r in rows])


def ref_line(ax, y: float, label: str, x: float, ha: str = "right") -> None:
    """회색 점선 참고선 + 선 바로 위의 라벨 (선과 겹치지 않게)."""
    ax.axhline(y, color=MUTED, linestyle=(0, (4, 3)), linewidth=1.2)
    ax.annotate(label, (x, y), xytext=(0, 3), textcoords="offset points", color=INK_2,
                va="bottom", ha=ha, fontsize=9)


def learning_curves() -> None:
    fig, ax = plt.subplots(figsize=(8, 5.6))
    groups = [("macro_nohandoff_s{}", "매크로 DQN (이관 금지)", SERIES[0]),
              ("macro_s{}", "매크로 DQN (이관 허용)", SERIES[1])]
    xmax = 0
    for pattern, label, color in groups:
        curves = [read_log(pattern.format(s)) for s in range(5)]
        n = min(len(c[0]) for c in curves)
        steps = curves[0][0][:n]
        vals = np.stack([c[1][:n] for c in curves])
        ax.fill_between(steps, vals.min(0), vals.max(0), color=color, alpha=0.15, linewidth=0)
        ax.plot(steps, vals.mean(0), color=color, label=f"{label} — 5 seed 평균, 음영은 최소~최대")
        ax.text(steps[-1], vals.mean(0)[-1], f"  {label}", color=INK, va="center", fontsize=9)
        xmax = max(xmax, steps[-1])
    s, v = read_log("v2_demo")
    ax.plot(s, v, color=SERIES[2], label="평면 DQN + 시연 (ablation)")
    ax.text(s[-1], v[-1], "  평면 DQN", color=INK, va="center", fontsize=9)
    ref_line(ax, -0.795, "중형 고정 (val 최강 baseline)", max(xmax, s[-1]))
    ax.set_xlim(0, max(xmax, s[-1]) * 1.2)
    ax.set_xlabel("학습 스텝")
    ax.set_ylabel("val 평균 보상 (400가구)")
    ax.set_title("DQN 학습 곡선 — 행동 공간 설계에 따른 차이")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=1, fontsize=8.5)
    fig.tight_layout()
    fig.savefig(OUT / "learning_curves.png", dpi=180)
    plt.close(fig)


def test_results() -> None:
    res = json.loads(Path("runs/eval/test/final.json").read_text())
    pol, agg = res["policies"], res["seed_aggregate"]
    rows = [("오라클 (상한)", pol["oracle"]["return"], 0, "ref"),
            ("매크로 DQN (이관 금지)", agg["macro_dqn_nohandoff"]["return"]["mean"],
             agg["macro_dqn_nohandoff"]["return"]["ci95"], "rl"),
            ("매크로 DQN (이관 허용)", agg["macro_dqn"]["return"]["mean"],
             agg["macro_dqn"]["return"]["ci95"], "rl"),
            ("임계값 cascade", pol["threshold"]["return"], 0, "base"),
            ("VoI 휴리스틱", pol["voi"]["return"], 0, "base"),
            ("항상 이관", pol["always_handoff"]["return"], 0, "ref"),
            ("greedy", pol["greedy"]["return"], 0, "base"),
            ("모두 질문", pol["ask_all"]["return"], 0, "base"),
            ("중형 고정", pol["greedy_medium"]["return"], 0, "base"),
            ("평면 DQN (ablation)", pol["flat_dqn_demo"]["return"], 0, "rl_flat")]
    colors = {"rl": SERIES[0], "rl_flat": SERIES[2], "base": SERIES[1], "ref": MUTED}
    fig, ax = plt.subplots(figsize=(8, 5))
    y = np.arange(len(rows))[::-1]
    for yi, (name, val, ci, kind) in zip(y, rows):
        ax.barh(yi, val, height=0.62, color=colors[kind], xerr=ci or None,
                error_kw={"ecolor": INK, "elinewidth": 1.2, "capsize": 3})
        pad = ci + 0.03  # 오차 막대 바깥에 값 라벨
        ax.text(val + (pad if val >= 0 else -pad), yi, f"{val:+.3f}" + (f" ± {ci:.3f}" if ci else ""),
                va="center", ha="left" if val >= 0 else "right", fontsize=8.5, color=INK)
    ax.set_yticks(y, [r[0] for r in rows])
    ax.axvline(0, color=INK_2, linewidth=0.8)
    ax.set_xlim(-1.55, 0.95)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("test 평균 보상 (1만 가구, 높을수록 좋음)")
    ax.set_title("test 최종 결과 — DQN은 5 seed 평균 ± 95% CI")
    handles = [plt.Rectangle((0, 0), 1, 1, color=colors[k]) for k in ("rl", "rl_flat", "base", "ref")]
    ax.legend(handles, ["강화학습 (매크로)", "강화학습 (평면, ablation)", "비학습 baseline", "참고 정책"],
              loc="lower right", fontsize=8.5)
    fig.tight_layout()
    fig.savefig(OUT / "test_results.png", dpi=180)
    plt.close(fig)


def parser_formats() -> None:
    fmt = json.loads(Path("data/parses/eval.json").read_text())["hard_by_format"]
    order = ["원 단위", "출생연도", "개월 수", "학년", "백만 단위 혼용", "출생연도 두 자리",
             "고유어 수사", "한글 수사", "연봉 환산"]
    parsers = [("rule", "규칙", SERIES[0]), ("small", "소형 Qwen3-1.7B", SERIES[1]),
               ("medium", "중형 Qwen3-8B", SERIES[2])]
    fig, ax = plt.subplots(figsize=(9, 4.4))
    x = np.arange(len(order))
    w = 0.26
    for i, (key, label, color) in enumerate(parsers):
        vals = [fmt[key][f] for f in order]
        ax.bar(x + (i - 1) * (w + 0.02), vals, width=w, color=color, label=label)
    ax.set_xticks(x, order, rotation=20, ha="right")
    ax.set_ylim(0, 1.2)
    ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.set_ylabel("정확도 (hard 유형)")
    ax.grid(axis="x", visible=False)
    ax.set_title("표현 형식별 해석기 정확도 — 어느 해석기도 모든 형식을 지배하지 않는다")
    ax.legend(ncol=3, loc="upper right", fontsize=8.5)
    fig.tight_layout()
    fig.savefig(OUT / "parser_formats.png", dpi=180)
    plt.close(fig)


def s1_convergence() -> None:
    r = json.loads(Path("runs/s1/result.json").read_text())
    eps = [c["episodes"] for c in r["q_learning"]]
    vals = [c["value"] for c in r["q_learning"]]
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(eps, vals, color=SERIES[0], marker="o", markersize=6, label="tabular Q-learning (탐욕 정책 가치)")
    for e, v in zip(eps, vals):
        ax.text(e, v - 0.012, f"{v:.3f}", ha="center", va="top", fontsize=8.5, color=INK)
    ax.set_xscale("log")
    ax.set_xlim(eps[0] * 0.7, eps[-1] * 2)
    ref_line(ax, r["v_star"], f"DP 최적 V* = {r['v_star']:.3f}", eps[0] * 0.8, ha="left")
    ref_line(ax, r["v_ask_all"], f"모두 질문 = {r['v_ask_all']:.3f}", eps[0] * 0.8, ha="left")
    ax.set_ylim(min(vals) - 0.04, r["v_star"] + 0.03)
    ax.set_xlabel("학습 에피소드 (로그 척도)")
    ax.set_ylabel("정책 가치 (정확 계산)")
    ax.set_title("S1 축소판 — Q-learning이 DP 최적값으로 수렴")
    ax.legend(loc="lower right", fontsize=8.5)
    fig.tight_layout()
    fig.savefig(OUT / "s1_convergence.png", dpi=180)
    plt.close(fig)


def behavior() -> None:
    data = json.loads(Path("runs/eval/behavior_val.json").read_text())
    types = ["clean", "hard", "vague", "off"]
    tnames = ["분명함", "해석 어려움", "애매함", "회피·엉뚱함"]
    pols = [("rl_macro_nohandoff", "매크로 DQN (5 seed)", SERIES[0]),
            ("threshold", "임계값 cascade", SERIES[1]), ("greedy_medium", "중형 고정", SERIES[2])]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.8), sharey=True)
    for ax, (key, title) in zip(axes, [("confirmed_after", "다시 물어본 비율"),
                                       ("medium", "중형 LLM으로 재해석한 비율")]):
        x = np.arange(len(types))
        w = 0.26
        for i, (p, label, color) in enumerate(pols):
            vals = [data[p]["rates"][t][key] for t in types]
            ax.bar(x + (i - 1) * (w + 0.02), vals, width=w, color=color, label=label)
            if p == "rl_macro_nohandoff":
                for xi, v in zip(x + (i - 1) * (w + 0.02), vals):
                    ax.text(xi, v + 0.02, f"{v:.2f}", ha="center", fontsize=8, color=INK)
        ax.set_xticks(x, tnames)
        ax.set_title(title, fontsize=11)
        ax.grid(axis="x", visible=False)
        ax.set_ylim(0, 1.12)
    axes[0].set_ylabel("답변 슬롯 중 비율 (val 2,000가구)")
    axes[0].set_xlabel("답변 유형 (정책에게는 보이지 않음)")
    axes[1].set_xlabel("답변 유형 (정책에게는 보이지 않음)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=3, fontsize=9, bbox_to_anchor=(0.5, -0.01))
    fig.suptitle("RL이 배운 것 — 문제 있는 답변일수록 다시 묻는다", x=0.01, ha="left",
                 fontsize=12, fontweight="bold", color=INK)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(OUT / "behavior.png", dpi=180)
    plt.close(fig)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for f in (learning_curves, test_results, parser_formats, s1_convergence, behavior):
        f()
        print(f"  {f.__name__}")
    print(f"→ {OUT}")


if __name__ == "__main__":
    main()

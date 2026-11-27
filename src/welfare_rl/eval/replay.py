"""test 재생 — 잠긴 test 평가를 같은 정책·같은 seed로 다시 돌려 답변 틀 기록만 추가한다.

    uv run python -m welfare_rl.eval.replay

규칙은 configs/posthoc.yaml [replay] (실행 전 커밋).
  - 평가 코드는 그대로이고 로깅(capture)만 켠다.
  - test에 올렸던 정책을 모두 재생한다.
  - 에피소드의 보상·TP·FP·FN·질문 수·턴 수가 잠긴 로그와 한 건이라도 다르면 결과를 버리고 중단한다.
  - 재생은 1회만 한다 (REPLAY_LOCK).
잠긴 로그(runs/eval/test/)는 건드리지 않는다. 산출물: runs/eval/test_replay/episodes.parquet
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

import numpy as np

from welfare_rl.agents.baselines import BASELINES, REFERENCES
from welfare_rl.agents.dqn import RUNS, load_policy
from welfare_rl.env.welfare_env import EnvConfig, EnvData, WelfareEnv
from welfare_rl.eval.episodes import episode_table, template_map
from welfare_rl.eval.final import GROUPS, SEEDS
from welfare_rl.eval.final import OUT as LOCKED
from welfare_rl.guardrails.core import GuardrailReport, load_config

OUT = Path("runs/eval/test_replay")
REPLAY_LOCK = OUT / "REPLAY_LOCK"
EVAL_SEED = 7   # final.py가 evaluate_policies에 넘긴 seed
CHECK_KEYS = ("household", "seed", "return", "tp", "fp", "fn", "asks", "confirms", "turns",
              "handoff", "parse_cost")


class ReplayMismatch(RuntimeError):
    pass


def make_checker(locked: dict[str, list[dict]]):
    def check(policy: str, i: int, row: dict) -> None:
        ref = locked[policy][i]
        for k in CHECK_KEYS:
            if row[k] != ref[k]:
                raise ReplayMismatch(f"{policy} #{i} (가구 {ref['household']}): {k} "
                                     f"재생 {row[k]!r} ≠ 잠긴 로그 {ref[k]!r}")
    return check


def locked_policies() -> dict:
    """final.py가 test에 올린 정책과 같은 이름·같은 순서."""
    policies = {**BASELINES, **REFERENCES,
                "flat_dqn_demo": load_policy(RUNS / "v2_demo" / "best.pt")}
    for group, pattern in GROUPS.items():
        for s in SEEDS:
            policies[f"{group}_s{s}"] = load_policy(RUNS / pattern.format(s) / "best.pt")
    return policies


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--retry-after-mismatch", action="store_true",
                    help="직전 시도가 불일치로 중단된 경우에만 다시 시도 (완료된 재생은 다시 못 한다)")
    args = ap.parse_args()
    if REPLAY_LOCK.exists():
        log = REPLAY_LOCK.read_text()
        if "완료" in log or not args.retry_after_mismatch:
            raise SystemExit(f"재생 기록이 있음 — 재실행 금지\n{log.strip()}")
    n = json.loads((LOCKED / "final.json").read_text())["n_households"]
    policies = locked_policies()
    locked = {name: [json.loads(x) for x in (LOCKED / f"{name}.jsonl").open()] for name in policies}

    OUT.mkdir(parents=True, exist_ok=True)
    previous = REPLAY_LOCK.read_text() if REPLAY_LOCK.exists() else ""
    REPLAY_LOCK.write_text(previous + f"{datetime.now().isoformat(timespec='seconds')} n={n} 시작\n")

    env = WelfareEnv(EnvConfig(split="test"), EnvData("test"))
    rng = np.random.default_rng(EVAL_SEED)   # evaluate_policies와 같은 표집
    households = rng.choice(len(env.data.truth), size=min(n, len(env.data.truth)), replace=False)
    seeds = rng.integers(1 << 31, size=len(households))
    report = GuardrailReport("agent", load_config()["agent"])
    try:
        table = episode_table(env, policies, households, seeds, report, template_map(),
                              on_row=make_checker(locked))
    except ReplayMismatch as e:
        REPLAY_LOCK.write_text(REPLAY_LOCK.read_text() + f"불일치로 중단: {e}\n")
        raise SystemExit(f"잠긴 로그와 불일치 → 재생 결과를 버린다.\n{e}") from None

    table.to_parquet(OUT / "episodes.parquet", index=False)
    n_eps = len(table)
    REPLAY_LOCK.write_text(REPLAY_LOCK.read_text()
                           + f"{datetime.now().isoformat(timespec='seconds')} 완료: 정책 {len(policies)}개, "
                             f"에피소드 {n_eps}개 모두 잠긴 로그와 일치\n")
    print(f"재생 완료: 정책 {len(policies)}개 × {n}가구 = {n_eps} 에피소드, 잠긴 로그와 전부 일치")
    print(f"→ {OUT / 'episodes.parquet'}")


if __name__ == "__main__":
    main()

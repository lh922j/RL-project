"""데이터·실험 파이프라인 러너. 단계마다 게이트를 통과해야 다음 단계로 간다.

    uv run python -m welfare_rl.pipeline              # 전체
    uv run python -m welfare_rl.pipeline --from rules # 특정 단계부터
    uv run python -m welfare_rl.pipeline --only rules

게이트
    1. 시작 전 단위 테스트 (pytest) — 실패하면 아무 단계도 돌리지 않는다
    2. 각 단계의 종료 코드 — 단계 내부 가드레일이 hard 위반 시 1을 반환한다
실행 기록은 runs/pipeline/<시각>.jsonl 에 남는다.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

LOG_DIR = Path("runs/pipeline")


@dataclass
class Stage:
    name: str
    module: str
    description: str


# 순서가 곧 의존 관계다. 새 단계는 여기에 추가한다.
STAGES = [
    Stage("households", "welfare_rl.data.households", "페르소나 → 가구 보강"),
    Stage("rules", "welfare_rl.rules.build", "서비스 규칙 가드레일 검사·내보내기"),
    Stage("s1", "welfare_rl.agents.small_mdp", "S1 축소판 DP 최적값 vs Q-learning (구현 검증)"),
    Stage("answers", "welfare_rl.answers.generate", "Gemma 4로 답변 틀·답변 생성 (이어하기 지원)"),
    Stage("corpus", "welfare_rl.answers.corpus", "분할별 답변 코퍼스 구성"),
    Stage("parses", "welfare_rl.parsers.run", "해석기 3종 출력 캐싱 (이어하기 지원)"),
    Stage("parse_eval", "welfare_rl.parsers.evaluate", "해석기 정확도 — go/no-go 기준 2"),
]


def run(cmd: list[str]) -> tuple[int, str, float]:
    start = time.time()
    proc = subprocess.run(cmd, check=False, capture_output=True, text=True)
    return proc.returncode, (proc.stdout + proc.stderr).strip(), time.time() - start


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", choices=[s.name for s in STAGES])
    ap.add_argument("--only", choices=[s.name for s in STAGES])
    ap.add_argument("--skip-tests", action="store_true")
    args = ap.parse_args()

    names = [s.name for s in STAGES]
    if args.only:
        stages = [s for s in STAGES if s.name == args.only]
    else:
        stages = STAGES[names.index(args.start):] if args.start else STAGES

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOG_DIR / f"{datetime.now():%Y%m%d-%H%M%S}.jsonl"
    records = []

    def record(name: str, code: int, out: str, secs: float) -> None:
        records.append({"stage": name, "exit": code, "seconds": round(secs, 1), "output": out})
        log_path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records))
        status = "통과" if code == 0 else "실패"
        print(f"[{status}] {name} ({secs:.1f}s)")
        tail = "\n".join(out.splitlines()[-8:])
        if tail:
            print("    " + tail.replace("\n", "\n    "))

    if not args.skip_tests:
        code, out, secs = run([sys.executable, "-m", "pytest", "-q"])
        record("unit-tests", code, out, secs)
        if code:
            sys.exit(f"단위 테스트 실패 → 중단 (기록: {log_path})")

    for stage in stages:
        code, out, secs = run([sys.executable, "-m", stage.module])
        record(stage.name, code, out, secs)
        if code:
            sys.exit(f"'{stage.name}' 게이트 실패 → 이후 단계 중단 (기록: {log_path})")
    print(f"전체 통과 (기록: {log_path})")


if __name__ == "__main__":
    main()

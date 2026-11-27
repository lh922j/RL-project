"""가드레일 공통 틀: 검사 결과를 모으고 soft/hard 모드에 따라 판정한다.

모드 (configs/guardrails.yaml 에서 단계·검사별로 지정)
    hard  위반 시 빌드 실패 (산출물을 내보내지 않음)
    soft  경고만 기록하고 진행 — 오탐을 검토한 뒤 hard로 승격한다
    off   검사하지 않음

같은 틀을 규칙(rules) · 파서 출력(parses) · 에이전트 실행(agent) 단계가 공유한다.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

import yaml

Mode = Literal["hard", "soft", "off"]
CONFIG_PATH = Path("configs/guardrails.yaml")


def load_config(path: Path = CONFIG_PATH) -> dict:
    return yaml.safe_load(path.read_text())


@dataclass
class Finding:
    stage: str
    check: str
    mode: Mode
    target: str        # 검사 대상 식별자 (예: servId)
    message: str


@dataclass
class GuardrailReport:
    stage: str
    modes: dict[str, Mode]
    findings: list[Finding] = field(default_factory=list)

    def mode(self, check: str) -> Mode:
        if check not in self.modes:
            raise KeyError(f"guardrails.yaml [{self.stage}]에 '{check}' 모드가 없습니다")
        return self.modes[check]

    def enabled(self, check: str) -> bool:
        return self.mode(check) != "off"

    def add(self, check: str, target: str, message: str) -> None:
        mode = self.mode(check)
        if mode != "off":
            self.findings.append(Finding(self.stage, check, mode, target, message))

    def failed_targets(self) -> set[str]:
        return {f.target for f in self.findings if f.mode == "hard"}

    @property
    def ok(self) -> bool:
        return not any(f.mode == "hard" for f in self.findings)

    def summary(self) -> str:
        counts = Counter((f.mode, f.check) for f in self.findings)
        n_hard = sum(v for (m, _), v in counts.items() if m == "hard")
        n_soft = sum(v for (m, _), v in counts.items() if m == "soft")
        lines = [f"[{self.stage}] hard 위반 {n_hard}건, soft 경고 {n_soft}건"]
        for (mode, check), n in sorted(counts.items()):
            lines.append(f"  {mode:4s} {check:22s} {n}")
        return "\n".join(lines)

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(asdict(f), ensure_ascii=False) + "\n"
                                for f in self.findings))

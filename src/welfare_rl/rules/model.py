"""서비스 자격 규칙 DSL과 평가기.

규칙은 조건 트리다.
    {"all": [...]}            모두 참
    {"any": [...]}            하나 이상 참
    {"not": {...}}            부정
    {"attr": "age", "gte": 65}  조건 하나 — 연산자 키는 정확히 하나

조건 연산자: eq, ne, in, not_in, lt, lte, gt, gte, between([lo, hi], 양끝 포함), exists(bool)
결측값(NaN)과의 비교는 거짓이다. 예: 자녀가 없으면 youngest_child_age < 9 는 거짓.
"""

from __future__ import annotations

from typing import Any, Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field, model_validator

OPERATORS = ("eq", "ne", "in", "not_in", "lt", "lte", "gt", "gte", "between", "exists")


class Evidence(BaseModel):
    quote: str                      # 원문(대상·선정기준)에서 그대로 옮긴 구절
    supports: str = ""              # 이 구절이 뒷받침하는 조건 설명


class Example(BaseModel):
    """골든 테스트 케이스: 가구 속성 → 기대 자격."""
    household: dict[str, Any]
    eligible: bool
    why: str = ""


class ServiceRule(BaseModel):
    service_id: str
    name: str
    status: Literal["draft", "reviewed", "excluded"] = "draft"
    rule: dict[str, Any] | None = None
    evidence: list[Evidence] = Field(default_factory=list)
    approximations: list[str] = Field(default_factory=list)
    dropped_conditions: list[str] = Field(default_factory=list)
    examples: list[Example] = Field(default_factory=list)
    exclude_reason: str = ""

    @model_validator(mode="after")
    def _check_status(self) -> ServiceRule:
        if self.status == "excluded":
            if not self.exclude_reason:
                raise ValueError("excluded 서비스는 exclude_reason이 필요합니다")
        elif self.rule is None:
            raise ValueError("rule이 없습니다")
        else:
            validate_tree(self.rule)
        return self


def validate_tree(node: Any, path: str = "rule") -> None:
    """트리 구조만 검사한다 (속성 이름·값 범위는 가드레일이 검사)."""
    if not isinstance(node, dict):
        raise ValueError(f"{path}: dict가 아닙니다")  # noqa: TRY004 — pydantic 검증 오류로 전달
    if "all" in node or "any" in node:
        key = "all" if "all" in node else "any"
        if len(node) != 1 or not isinstance(node[key], list) or not node[key]:
            raise ValueError(f"{path}.{key}: 비어 있지 않은 리스트 하나만 허용")
        for i, child in enumerate(node[key]):
            validate_tree(child, f"{path}.{key}[{i}]")
    elif "not" in node:
        if len(node) != 1:
            raise ValueError(f"{path}.not: 다른 키와 함께 쓸 수 없습니다")
        validate_tree(node["not"], f"{path}.not")
    elif "attr" in node:
        ops = [k for k in node if k in OPERATORS]
        extra = set(node) - {"attr", "note", *OPERATORS}
        if len(ops) != 1 or extra:
            raise ValueError(f"{path}: 연산자는 정확히 하나 ({ops}), 알 수 없는 키 {sorted(extra)}")
        if ops[0] == "between" and (not isinstance(node["between"], list)
                                    or len(node["between"]) != 2):
            raise ValueError(f"{path}: between은 [lo, hi]")
        if ops[0] in ("in", "not_in") and not isinstance(node[ops[0]], list):
            raise ValueError(f"{path}: {ops[0]}은 리스트")
    else:
        raise ValueError(f"{path}: all/any/not/attr 중 하나가 필요합니다")


def iter_conditions(node: dict[str, Any]):
    """트리의 모든 조건(leaf)을 순회한다."""
    if "all" in node or "any" in node:
        for child in node.get("all", node.get("any")):
            yield from iter_conditions(child)
    elif "not" in node:
        yield from iter_conditions(node["not"])
    else:
        yield node


def _condition(cond: dict[str, Any], df: pd.DataFrame) -> np.ndarray:
    col = df[cond["attr"]]
    op = next(k for k in cond if k in OPERATORS)
    v = cond[op]
    if op == "exists":
        res = col.notna() if v else col.isna()
    elif op == "eq":
        res = col == v
    elif op == "ne":
        res = col.notna() & (col != v)
    elif op == "in":
        res = col.isin(v)
    elif op == "not_in":
        res = col.notna() & ~col.isin(v)
    elif op == "between":
        res = (col >= v[0]) & (col <= v[1])
    else:
        res = {"lt": col < v, "lte": col <= v, "gt": col > v, "gte": col >= v}[op]
    return res.fillna(False).to_numpy(dtype=bool)


def evaluate_one(cond: dict[str, Any], x: Any) -> bool:
    """조건 하나를 스칼라 값에 평가한다 (_condition과 같은 의미, 환경의 매 스텝용 빠른 경로)."""
    op = next(k for k in cond if k in OPERATORS)
    v = cond[op]
    missing = x is None or (isinstance(x, float) and np.isnan(x))
    if op == "exists":
        return (not missing) if v else missing
    if missing:
        return False
    if op == "eq":
        return x == v
    if op == "ne":
        return x != v
    if op == "in":
        return x in v
    if op == "not_in":
        return x not in v
    if op == "between":
        return v[0] <= x <= v[1]
    return {"lt": x < v, "lte": x <= v, "gt": x > v, "gte": x >= v}[op]


def evaluate(node: dict[str, Any], df: pd.DataFrame) -> np.ndarray:
    """규칙을 가구 DataFrame 전체에 대해 벡터화 평가 → bool 배열."""
    if "all" in node:
        return np.logical_and.reduce([evaluate(c, df) for c in node["all"]])
    if "any" in node:
        return np.logical_or.reduce([evaluate(c, df) for c in node["any"]])
    if "not" in node:
        return ~evaluate(node["not"], df)
    return _condition(node, df)

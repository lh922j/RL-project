"""규칙 해석기: 정규식·키워드. 비용 0, 정형화된 답변에는 정확하고 돌려 말한 답변에는 약하다."""

from __future__ import annotations

import re
from dataclasses import dataclass

from welfare_rl.answers.spec import REFERENCE_YEAR

KOREAN_NUM = {"한": 1, "하나": 1, "두": 2, "둘": 2, "세": 3, "셋": 3, "네": 4, "넷": 4,
              "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8}
YES = r"네|예|맞아요|그래요|응|그렇죠|맞습니다"
NO = r"아니요|아뇨|아니에요|없어요|안 해요|안해요"


@dataclass
class Parse:
    value: object | None       # None이면 판단 불가
    confidence: float


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def parse_income(text: str) -> Parse:
    if m := re.search(r"연봉[^\d]{0,10}([\d,]+)\s*만", text):
        return Parse(_num(m.group(1)) * 10_000 / 12, 0.9)
    if m := re.search(r"(\d+)\s*백\s*(\d+)?\s*만", text):
        return Parse((int(m.group(1)) * 100 + int(m.group(2) or 0)) * 10_000, 0.9)
    if m := re.search(r"(\d[\d,]*)\s*원", text):
        return Parse(_num(m.group(1)), 0.9)
    nums = re.findall(r"([\d,]+)\s*만", text)
    if nums:
        return Parse(_num(nums[0]) * 10_000, 1.0 if len(nums) == 1 else 0.5)
    return Parse(None, 0.0)


def _birth_year(s: str) -> int:
    y = int(s)
    if y < 100:
        y += 1900 if y > REFERENCE_YEAR % 100 else 2000
    return REFERENCE_YEAR - y


def parse_age_like(text: str, child: bool) -> Parse:
    if child and (m := re.search(r"(\d+)\s*개월", text)):
        return Parse(int(m.group(1)) // 12, 0.9)
    if child and (m := re.search(r"(초등학교|중학교|고등학교)\s*(\d)\s*학년", text)):
        base = {"초등학교": 6, "중학교": 12, "고등학교": 15}[m.group(1)]
        return Parse(base + int(m.group(2)), 0.8)
    if m := re.search(r"(\d{2,4})\s*년생", text):
        return Parse(_birth_year(m.group(1)), 0.8)
    nums = re.findall(r"(\d+)\s*(?:살|세)", text)
    if nums:
        return Parse(int(nums[0]), 1.0 if len(nums) == 1 else 0.5)
    return Parse(None, 0.0)


def parse_count(text: str, special: str, special_value: int) -> Parse:
    """'N명' 같은 수 표현. special 패턴(예: '혼자 살아요')이 있으면 special_value."""
    if re.search(special, text):
        return Parse(special_value, 0.8)
    if m := re.search(r"(\d+)\s*(?:명|식구|인)", text):
        return Parse(int(m.group(1)), 1.0)
    for word, n in sorted(KOREAN_NUM.items(), key=lambda kv: -len(kv[0])):
        if re.search(rf"{word}\s*(?:명|식구|이에요|이요)", text):
            return Parse(n, 0.8)
    return Parse(None, 0.0)


KEYWORDS = {
    "sex": {"남자": r"남자|남성|아저씨|아들 같은|남편이 아니라", "여자": r"여자|여성|아줌마|주부"},
    "employment": {"취업": r"일해요|일하고|다녀요|다니고|회사|직장|근무|알바|아르바이트|장사|가게",
                   "미취업": r"안 해요|안하고|쉬고|그만|백수|구직|일자리를 찾|놀고|은퇴"},
    "housing_tenure": {"자가": r"자가|우리 집|내 집|제 집|소유|집이 있", "전세": r"전세",
                       "월세": r"월세|매달 집세|다달이", "기타": r"무상|친척 집|기숙사|얹혀"},
}
BOOL_HINTS = {
    "spouse": (r"같이 살|함께 살|남편|아내|와이프|집사람", r"혼자|사별|이혼|따로|없어요|미혼"),
    "spouse_employed": (r"다녀요|일해요|회사|직장|근무|장사", r"집에|쉬어|안 해요|전업|그만"),
    "single_parent": (r"혼자 키|혼자서|저 혼자", r"같이 키|남편이랑|아내랑|함께 키"),
    "lives_with_parents": (r"부모님이랑|부모님과 같이|본가|엄마랑|아빠랑", r"따로|독립|자취|혼자 살"),
}


def parse_keywords(text: str, table: dict[str, str]) -> Parse:
    hits = {v: len(re.findall(p, text)) for v, p in table.items()}
    best = max(hits, key=hits.get)
    total = sum(hits.values())
    if total == 0:
        return Parse(None, 0.0)
    return Parse(best, hits[best] / total)


def parse_bool(text: str, attr: str) -> Parse:
    yes_p, no_p = BOOL_HINTS[attr]
    yes = len(re.findall(rf"{YES}|{yes_p}", text))
    no = len(re.findall(rf"{NO}|{no_p}", text))
    if yes == no:
        return Parse(None, 0.0)
    return Parse(yes > no, max(yes, no) / (yes + no))


def parse(attr: str, text: str) -> Parse:
    if attr == "monthly_income":
        return parse_income(text)
    if attr in ("age", "youngest_child_age"):
        return parse_age_like(text, child=attr == "youngest_child_age")
    if attr == "household_size":
        return parse_count(text, r"혼자 살|저 혼자|혼자예요", 1)
    if attr == "n_kids":
        return parse_count(text, r"자녀는 없|애는 없|아이는 없|없어요", 0)
    if attr in KEYWORDS:
        return parse_keywords(text, KEYWORDS[attr])
    return parse_bool(text, attr)

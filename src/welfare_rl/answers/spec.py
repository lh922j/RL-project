"""답변 생성 사양: 속성별 질문, 생성 방식, 애매함 유형, 수치 렌더러.

생성 방식
    slot  LLM은 말투가 담긴 틀만 쓴다 ("에휴… {VALUE} 정도요"). 숫자는 렌더러가 유형에 맞게 채운다.
          → 정답값이 코드로 보장된다. (monthly_income, age, youngest_child_age)
    full  값의 종류가 적은 속성은 LLM이 (속성, 값, 유형)마다 답변 전체를 쓴다.

애매함 유형과 텍스트 정답(stated)
    clean  직접적이고 분명함                       → stated = exact
    hard   해석이 어렵지만 답은 하나로 정해짐        → stated = exact (해석기가 틀리기 쉬움 → 재해석 대상)
    vague  텍스트만으로 값을 정할 수 없음            → stated = interval 또는 unknown (재확인 대상)
    off    다른 대상의 값을 말하거나 답을 피함       → stated = other 또는 none
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

TYPES = ("clean", "hard", "vague", "off")
REFERENCE_YEAR = 2026

QUESTIONS = {
    "age": "실례지만 나이가 어떻게 되세요?",
    "sex": "성별을 여쭤봐도 될까요?",
    "household_size": "같이 사는 가족이 본인 포함해서 몇 명이세요?",
    "n_kids": "같이 사는 자녀(손자녀 포함)가 몇 명이에요?",
    "youngest_child_age": "막내 자녀는 몇 살이에요?",
    "spouse": "배우자분과 함께 사세요?",
    "spouse_employed": "배우자분은 일을 하세요?",
    "single_parent": "혼자서 아이를 키우고 계신가요?",
    "lives_with_parents": "부모님과 같이 사세요?",
    "employment": "지금 일을 하고 계세요?",
    "housing_tenure": "지금 사는 집은 자가, 전세, 월세 중 어떤 거예요?",
    "monthly_income": "가구 전체 한 달 소득이 대략 얼마쯤 되세요?",
}

SLOT_ATTRS = ("monthly_income", "age", "youngest_child_age")

# full 생성 속성: 값 → LLM에게 줄 의미 설명
FULL_VALUES: dict[str, dict] = {
    "sex": {"남자": "남성", "여자": "여성"},
    "employment": {"취업": "현재 일을 하고 있음(직장·자영업·아르바이트 포함)", "미취업": "현재 일을 하지 않음"},
    "spouse": {True: "배우자와 함께 살고 있음", False: "배우자가 없거나 따로 삶"},
    "spouse_employed": {True: "배우자가 일을 하고 있음", False: "배우자가 일을 하지 않음"},
    "single_parent": {True: "혼자서 자녀(또는 손자녀)를 키우고 있음", False: "혼자 키우는 것이 아님"},
    "lives_with_parents": {True: "부모님과 함께 살고 있음", False: "부모님과 따로 살고 있음"},
    "housing_tenure": {"자가": "본인(가족) 소유 집", "전세": "전세로 살고 있음",
                       "월세": "월세로 살고 있음", "기타": "무상으로 지내거나 기숙사·친척 집 등"},
    "household_size": {n: f"본인 포함 {n}명이 함께 삶" for n in range(1, 7)},
    "n_kids": {n: f"함께 사는 자녀가 {n}명" for n in range(4)},
}

TYPE_GUIDE = {
    "clean": "질문에 직접적이고 분명하게 답한다.",
    "hard": "값을 단어 그대로 말하지 않고 돌려서 말하되, 듣는 사람이 정답을 하나로 확정할 수 있게 한다.",
    "vague": "정답을 확정할 수 없도록 애매하게 답한다. 두 가지 이상으로 해석될 수 있어야 한다.",
    "off": "질문의 핵심을 피하거나, 다른 사람 이야기를 하거나, 대답을 꺼린다. 정답을 알 수 없어야 한다.",
}


@dataclass
class Rendered:
    text: str
    kind: str                      # exact | interval | other | none
    value: float | None = None
    lo: float | None = None
    hi: float | None = None
    tolerance: float = 0.0         # exact 판정 허용 오차 (년생 표기 등)
    note: str = ""
    meta: dict = field(default_factory=dict)


SINO = "일이삼사오육칠팔구"
NATIVE_TENS = {1: "열", 2: "스물", 3: "서른", 4: "마흔", 5: "쉰", 6: "예순", 7: "일흔", 8: "여든", 9: "아흔"}
NATIVE_ONES = {1: "한", 2: "두", 3: "세", 4: "네", 5: "다섯", 6: "여섯", 7: "일곱", 8: "여덟", 9: "아홉"}


def sino(n: int) -> str:
    """한자어 수사 (1~9999): 230 → 이백삼십, 1500 → 천오백."""
    out = ""
    for unit, place in (("천", 1000), ("백", 100), ("십", 10), ("", 1)):
        d, n = divmod(n, place)
        if d:
            out += ("" if d == 1 and unit else SINO[d - 1]) + unit
    return out or "영"


def native_age(n: int) -> str:
    """고유어 수사 + 살 (1~99): 45 → 마흔다섯 살, 20 → 스무 살, 21 → 스물한 살."""
    tens, ones = divmod(n, 10)
    if tens == 2 and ones == 0:
        return "스무 살"
    return f"{NATIVE_TENS.get(tens, '')}{NATIVE_ONES.get(ones, '')} 살"


def _man(won: float) -> int:
    return round(won / 10_000)


def render_income(v: float, kind: str, rng: random.Random, monthly_context: bool = False) -> Rendered:
    """monthly_context: 틀에 이미 '한 달에' 같은 월 표현이 있으면 연봉 환산·월 접두어를 쓰지 않는다."""
    m = _man(v)
    if kind == "clean":
        text = rng.choice([f"{m}만 원"] if monthly_context else
                          [f"{m}만 원", f"월 {m}만 원", f"한 달에 {m}만 원"])
        return Rendered(text, "exact", m * 10_000)
    if kind == "hard":
        options = [(f"{m * 10_000:,}원", "원 단위")]
        if not monthly_context:
            options.append((f"연봉으로 치면 {m * 12:,}만 원", "연봉 환산"))
        if m > 0:
            options.append((f"{sino(m)}만 원", "한글 수사"))
        if m >= 100 and m % 10 == 0:
            h, t = divmod(m, 100)
            options.append((f"{h}백{'' if t == 0 else f' {t}'}만 원", "백만 단위 혼용"))
        text, note = rng.choice(options)
        return Rendered(text, "exact", m * 10_000, note=note)
    if kind == "vague":
        lo = (m // 50) * 50
        if rng.random() < 0.5:
            return Rendered(f"{lo}에서 {lo + 100}만 원 사이", "interval",
                            lo=lo * 10_000, hi=(lo + 100) * 10_000)
        return Rendered(f"{lo}만 원 좀 넘게", "interval", lo=lo * 10_000, hi=(lo + 50) * 10_000)
    personal = int(round(m * rng.uniform(0.4, 0.7), -1))
    return Rendered(f"{personal}만 원", "other", personal * 10_000, note="본인 소득만 말함")


def render_age(a: float, kind: str, rng: random.Random) -> Rendered:
    a = round(a)  # 코퍼스 격자값은 float로 들어온다
    if kind == "clean":
        return Rendered(rng.choice([f"{a}살", f"{a}세", f"만 {a}세"]), "exact", a)
    if kind == "hard":
        y = REFERENCE_YEAR - a
        options = [(f"{y}년생", "출생연도", 1), (f"{y % 100:02d}년생", "출생연도 두 자리", 1)]
        if a < 100:
            options.append((native_age(a), "고유어 수사", 0))
        text, note, tol = rng.choice(options)
        return Rendered(text, "exact", a, tolerance=tol, note=note)
    if kind == "vague":
        d = (a // 10) * 10
        part, lo, hi = rng.choice([("초반", d, d + 3), ("중반", d + 3, d + 6), ("후반", d + 6, d + 9)])
        return Rendered(f"{d}대 {part}", "interval", lo=lo, hi=hi)
    other = a + rng.choice([-3, -2, 2, 3, 5])
    return Rendered(f"{other}살", "other", other, note="배우자 등 다른 사람 나이")


SCHOOL = [(7, 12, "초등학교", 6), (13, 15, "중학교", 12), (16, 18, "고등학교", 15)]


def render_child_age(c: float, kind: str, rng: random.Random) -> Rendered:
    c = round(c)
    if kind == "clean":
        if c == 0:
            months = rng.randint(1, 11)
            return Rendered(f"{months}개월", "exact", 0)
        return Rendered(rng.choice([f"{c}살", f"만 {c}세"]), "exact", c)
    if kind == "hard":
        for lo, hi, name, base in SCHOOL:
            if lo <= c <= hi and rng.random() < 0.6:
                return Rendered(f"{name} {c - base}학년", "exact", c, tolerance=1, note="학년")
        if c <= 2:
            return Rendered(f"{c * 12 + rng.randint(0, 11)}개월", "exact", c, note="개월 수")
        if rng.random() < 0.5:
            return Rendered(native_age(c), "exact", c, note="고유어 수사")
        return Rendered(f"{REFERENCE_YEAR - c}년생", "exact", c, tolerance=1, note="출생연도")
    if kind == "vague":
        for lo, hi, name, _ in SCHOOL:
            if lo <= c <= hi:
                return Rendered(f"{name}에 다녀요", "interval", lo=lo, hi=hi)
        if c <= 6:
            return Rendered("아직 미취학이에요", "interval", lo=0, hi=6)
        return Rendered("이제 다 컸어요", "interval", lo=19, hi=60)
    older = c + rng.randint(2, 6)
    return Rendered(f"{older}살", "other", older, note="큰아이 나이")


RENDERERS = {"monthly_income": render_income, "age": render_age,
             "youngest_child_age": render_child_age}

# slot 틀의 종류: normal은 clean/hard/vague 렌더러와, off는 off 렌더러와 결합. evasive는 값 없이 회피.
SLOT_FRAMES = {
    "monthly_income": {
        "normal": "가구 전체 한 달 소득을 말한다",
        "off": "가구 전체가 아니라 본인 월급만 말한다",
    },
    "age": {
        "normal": "본인 나이를 말한다",
        "off": "본인이 아니라 배우자나 다른 가족의 나이를 말한다",
    },
    "youngest_child_age": {
        "normal": "막내 자녀의 나이를 말한다",
        "off": "막내가 아니라 큰아이 나이를 말한다",
    },
}

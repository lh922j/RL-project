"""서비스 선정기준을 키워드로 1차 분류한다 (go/no-go 점검용, LLM 규칙 변환 전 단계).

    uv run python -m welfare_rl.data.triage_services

등급:
    A  스키마 속성(나이·가구·자녀·소득·주거·취업 등)만으로 판정 가능
    B  근사 가정을 두면 판정 가능 (수급자·차상위 → 소득 구간, 재산 기준 무시 등)
    C  스키마에 없는 조건이 대상 정의의 핵심 (장애·보훈·질환·임신 등)
    X  개인 자격 판정 대상이 아님 (기관·사업주 지원, 누구나 이용하는 보편 서비스)

키워드가 등장해도 필수 조건이 아닐 수 있으므로("장애인 우선 지원") 결과는 대략적인 범위다.
정확한 판정은 LLM 규칙 변환과 수동 검수에서 한다.

산출물: data/services/triage.jsonl
"""

from __future__ import annotations

import html
import json
import re
from collections import Counter
from pathlib import Path

DETAILS_PATH = Path("data/raw/services/details.jsonl")
OUT_PATH = Path("data/services/triage.jsonl")

# 스키마에 없는 조건 → C
UNDECIDABLE = {
    "장애": r"장애(?!물)",
    "보훈": r"보훈|국가유공자|유족|참전|5[·.]18|독립유공",
    "다문화·북한이탈": r"다문화|북한이탈|탈북|결혼이민|외국인",
    "질환·환자": r"질환|환자|희귀|난치|치매|암\s*환자|투병|진단",
    "임신·출산": r"임신|임산부|출산|산모|난임|태아",
    "농어업": r"농업인|어업인|농어업|농어민|임업인|축산",
    "학생·재학": r"재학|대학생|학생|휴학|학교\s*밖",
    "산재·재해": r"산업재해|산재|재해|피해자|범죄",
    "노숙·시설": r"노숙|쉼터|입소|시설\s*입소|수용자|출소|교정",
    "사업자": r"소상공인|사업자|자영업자|기업|창업",
    "군·병역": r"군인|장병|전역|제대|병역|복무",
}
# 근사 가정이 필요한 조건 → B
APPROXIMABLE = {
    "수급자·차상위": r"수급자|수급가구|차상위|기초생활",
    "재산·소득인정액": r"재산|소득인정액|건강보험료|금융재산|자동차",
}
# 스키마로 판정할 수 있는 조건 (A의 근거)
DECIDABLE = {
    "나이": r"만\s*\d+\s*세|\d+\s*세\s*(이상|이하|미만|초과)|청년|노인|어르신|고령",
    "소득": r"중위\s*소득|소득\s*\d|저소득",
    "자녀·아동": r"자녀|아동|영유아|영아|유아|청소년|다자녀",
    "가구": r"한부모|조손|1인\s*가구|독거|가구원",
    "주거": r"무주택|전세|월세|임차|주택",
    "취업": r"미취업|구직|실업|취업|근로자|맞벌이",
}


# 개인이 아니라 기관을 지원하거나, 조건 없이 누구나 이용 → X
INSTITUTION_NAME = r"운영\s*지원|운영$|설치|단체\s*지원|인건비|센터\s*운영"
INSTITUTION_TARGET = r"법인|단체|사업주|기관|어린이집을|센터.{0,10}(설치|운영)"
UNIVERSAL_TARGET = r"국민\s*모두|모든\s*국민|누구나|일반\s*국민"
# 재학 조건이 초중고 자녀를 가리키면 자녀 나이로 근사할 수 있다
SCHOOL_CHILD = r"초[·,]?\s*중[·,]?\s*고|초등학교|중학교|고등학교|초중고"


def clean(text: str | None) -> str:
    # API 원문은 HTML 엔티티가 이중 인코딩되어 있다 (&amp;#9312; 등)
    return html.unescape(html.unescape(text or "")).replace("\r", "\n").strip()


def hits(patterns: dict[str, str], text: str) -> list[str]:
    return [name for name, pat in patterns.items() if re.search(pat, text)]


def triage(detail: dict) -> dict:
    target = clean(detail.get("tgtrDtlCn"))
    criteria = clean(detail.get("slctCritCn"))
    text = f"{target}\n{criteria}"
    hard = hits(UNDECIDABLE, text)
    approx = hits(APPROXIMABLE, text)
    soft = hits(DECIDABLE, text)
    if "학생·재학" in hard and re.search(SCHOOL_CHILD, text) and not re.search(r"대학", text):
        hard.remove("학생·재학")
        approx.append("학령기 자녀")
    name = detail.get("servNm", "")
    institutional = (re.search(INSTITUTION_NAME, name)
                     or re.search(INSTITUTION_TARGET, target[:80])
                     or re.search(UNIVERSAL_TARGET, target))
    if institutional:
        grade = "X"
    else:
        grade = "C" if hard else ("B" if approx else ("A" if soft else "?"))
    return {
        "servId": detail["servId"],
        "servNm": detail.get("servNm", ""),
        "ministry": detail.get("jurMnofNm", ""),
        "grade": grade,
        "undecidable": hard,
        "approximable": approx,
        "decidable": soft,
        "text_len": len(text),
    }


def main() -> None:
    details = [json.loads(line) for line in DETAILS_PATH.read_text().splitlines() if line.strip()]
    rows = [triage(d) for d in details]
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))

    grades = Counter(r["grade"] for r in rows)
    print(f"서비스 {len(rows)}개 → {OUT_PATH}")
    for g in "ABCX?":
        print(f"  {g}: {grades.get(g, 0)}")
    print("C 사유 (중복 포함):", Counter(h for r in rows for h in r["undecidable"]).most_common())
    only_one = Counter(r["undecidable"][0] for r in rows if len(r["undecidable"]) == 1)
    print("C 중 사유가 하나뿐인 서비스:", only_one.most_common())


if __name__ == "__main__":
    main()

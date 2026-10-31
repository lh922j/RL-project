"""한국사회보장정보원 중앙부처 복지서비스 API 수집.

    uv run python -m welfare_rl.data.collect_services

산출물 (data/raw/services/):
    list.jsonl     목록 API 원본 (서비스당 1행)
    details.jsonl  상세 API 원본 (서비스당 1행, 이미 받은 servId는 건너뜀 → 재실행 시 이어받기)
"""

from __future__ import annotations

import argparse
import json
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import unquote

import httpx
from tqdm import tqdm

BASE = "https://apis.data.go.kr/B554287/NationalWelfareInformationsV001"
LIST_URL = f"{BASE}/NationalWelfarelistV001"
DETAIL_URL = f"{BASE}/NationalWelfaredetailedV001"
OUT_DIR = Path("data/raw/services")


def load_api_key(env_path: Path = Path(".env")) -> str:
    for line in env_path.read_text().splitlines():
        if line.startswith("DATA_GO_KR_API_KEY="):
            # Encoding 키가 들어와도 동작하도록 디코딩 (httpx가 다시 인코딩함)
            return unquote(line.split("=", 1)[1].strip())
    raise RuntimeError(f"DATA_GO_KR_API_KEY가 {env_path}에 없습니다")


def element_to_obj(el: ET.Element) -> dict | str:
    """XML 요소를 dict로 변환. 같은 태그가 반복되면 list로 모은다."""
    children = list(el)
    if not children:
        return (el.text or "").strip()
    out: dict = {}
    for child in children:
        value = element_to_obj(child)
        if child.tag in out:
            if not isinstance(out[child.tag], list):
                out[child.tag] = [out[child.tag]]
            out[child.tag].append(value)
        else:
            out[child.tag] = value
    return out


class QuotaExceeded(RuntimeError):
    """일일 호출 한도 초과 (개발계정: 상세 API 100건/일)."""


def call(client: httpx.Client, url: str, params: dict, retries: int = 3) -> dict:
    # 오류 메시지에 serviceKey가 담긴 URL이 찍히지 않도록 URL 대신 servId 등만 남긴다
    where = {k: v for k, v in params.items() if k != "serviceKey"}
    for attempt in range(retries):
        try:
            r = client.get(url, params=params)
        except httpx.TransportError as e:
            if attempt == retries - 1:
                raise RuntimeError(f"네트워크 오류 {type(e).__name__}: {where}") from None
            time.sleep(2**attempt)
            continue
        if r.status_code == 429 or b"LIMITED_NUMBER_OF_SERVICE_REQUESTS" in r.content:
            raise QuotaExceeded(f"일일 한도 초과 (limit={r.headers.get('x-ratelimit-limit')})")
        if r.status_code != 200:
            if attempt == retries - 1:
                raise RuntimeError(f"HTTP {r.status_code}: {where}")
            time.sleep(2**attempt)
            continue
        root = ET.fromstring(r.content)
        if root.tag == "OpenAPI_ServiceResponse":  # 인증 오류 등
            raise RuntimeError(f"{root.findtext('.//errMsg')}: {where}")
        body = element_to_obj(root)
        code = body.get("resultCode", "0")
        if code != "0":
            raise RuntimeError(f"resultCode={code} {body.get('resultMessage')}: {where}")
        return body
    raise AssertionError("unreachable")


def fetch_list(client: httpx.Client, key: str, rows: int = 100) -> list[dict]:
    items: list[dict] = []
    page = 1
    while True:
        body = call(client, LIST_URL, {"serviceKey": key, "callTp": "L", "pageNo": page,
                                       "numOfRows": rows, "srchKeyCode": "001"})
        batch = body.get("servList", [])
        items.extend(batch if isinstance(batch, list) else [batch])
        total = int(body["totalCount"])
        if len(items) >= total or not batch:
            return items
        page += 1


# 페르소나 속성으로 판정할 수 없는 대상·부처·주제 → 상세 수집을 뒤로 미룬다 (제외는 아님)
UNDECIDABLE_TARGETS = {"장애인", "보훈대상자", "다문화·탈북민"}
UNDECIDABLE_MINISTRIES = {"국가보훈부", "통일부"}
UNDECIDABLE_THEMES = {"법률", "입양·위탁", "신체건강", "정신건강"}


def split_tags(value: str | None) -> set[str]:
    return {t.strip() for t in (value or "").split(",") if t.strip()}


def priority(service: dict) -> int:
    """낮을수록 먼저 수집. 판정 불가 신호 개수."""
    score = 0
    targets = split_tags(service.get("trgterIndvdlArray"))
    if targets and targets <= UNDECIDABLE_TARGETS:
        score += 2
    if service.get("jurMnofNm") in UNDECIDABLE_MINISTRIES:
        score += 2
    themes = split_tags(service.get("intrsThemaArray"))
    if themes and themes <= UNDECIDABLE_THEMES:
        score += 1
    return score


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh-list", action="store_true", help="목록을 다시 받는다")
    ap.add_argument("--sleep", type=float, default=0.1)
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    key = load_api_key()
    list_path, detail_path = OUT_DIR / "list.jsonl", OUT_DIR / "details.jsonl"

    with httpx.Client(timeout=30) as client:
        services = read_jsonl(list_path)
        if args.refresh_list or not services:
            services = fetch_list(client, key)
            list_path.write_text(
                "".join(json.dumps(s, ensure_ascii=False) + "\n" for s in services))
        print(f"목록: {len(services)}개")

        done = {d["servId"] for d in read_jsonl(detail_path)}
        pending = sorted((s for s in services if s["servId"] not in done), key=priority)
        todo = [s["servId"] for s in pending]
        n_first = sum(priority(s) == 0 for s in pending)
        print(f"상세: 완료 {len(done)}개, 남은 {len(todo)}개 (우선 수집 대상 {n_first}개)")

        fetched = 0
        with detail_path.open("a") as f:
            try:
                for serv_id in tqdm(todo, desc="details"):
                    body = call(client, DETAIL_URL,
                                {"serviceKey": key, "callTp": "D", "servId": serv_id})
                    f.write(json.dumps(body, ensure_ascii=False) + "\n")
                    f.flush()
                    fetched += 1
                    time.sleep(args.sleep)
            except QuotaExceeded as e:
                print(f"\n{e} — 이번 실행 {fetched}건 저장. 내일 같은 명령으로 이어받습니다.")


if __name__ == "__main__":
    main()

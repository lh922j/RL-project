"""상용 API 해석기 — configs/posthoc.yaml [api_parser_check] (사후 확인, test 문장은 쓰지 않는다).

    uv run python -m welfare_rl.parsers.api --limit 20          # 시험
    uv run python -m welfare_rl.parsers.api                     # train·val 전체 (이어서 실행 가능)

로컬 해석기와 같은 지시문(SYSTEM, user_prompt)과 같은 검증(validate)을 쓴다.
API 키는 .env의 OPENAI_API_KEY에서 읽고, 어떤 출력·오류에도 찍히지 않게 가린다.
산출물: data/parses/parses_api.jsonl (기존 parses.jsonl은 건드리지 않는다)
"""

from __future__ import annotations

import argparse
import json
import math
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pandas as pd

from welfare_rl.guardrails.core import GuardrailReport, load_config
from welfare_rl.parsers.run import CORPUS_PATH, SYSTEM, user_prompt, validate

OUT_PATH = Path("data/parses/parses_api.jsonl")
URL = "https://api.openai.com/v1/chat/completions"
SPLITS = ("train", "val")          # test는 잠금 — 보내지 않는다


class ApiError(RuntimeError):
    """키가 들어가지 않은 오류 메시지만 담는다."""


def load_key() -> str:
    for line in Path(".env").read_text().splitlines():
        if line.startswith("OPENAI_API_KEY="):
            key = line.split("=", 1)[1].strip().strip('"').strip("'")
            if key:
                return key
    raise ApiError(".env에 OPENAI_API_KEY가 비어 있습니다")


def call(client: httpx.Client, key: str, model: str, system: str, user: str, logprobs: bool) -> dict:
    body = {"model": model, "max_completion_tokens": 400,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if logprobs:
        body["logprobs"] = True
    for attempt in range(5):
        t0 = time.time()
        try:
            r = client.post(URL, headers={"Authorization": f"Bearer {key}"}, json=body, timeout=60)
        except httpx.HTTPError as e:              # URL·헤더가 섞이지 않게 종류만 남긴다
            if attempt == 4:
                raise ApiError(f"네트워크 오류: {type(e).__name__}") from None
            time.sleep(2 ** attempt)
            continue
        if r.status_code == 200:
            d = r.json()
            ch = d["choices"][0]
            lp = [t["logprob"] for t in ((ch.get("logprobs") or {}).get("content") or [])]
            return {"text": ch["message"].get("content") or "", "min_logprob": min(lp) if lp else None,
                    "latency_ms": (time.time() - t0) * 1000, "usage": d.get("usage", {})}
        if r.status_code in (429, 500, 502, 503) and attempt < 4:
            time.sleep(2 ** attempt)
            continue
        raise ApiError(f"HTTP {r.status_code}: {r.text.replace(key, '***')[:300]}")
    raise ApiError("재시도 초과")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="gpt-5.6-luna")
    ap.add_argument("--name", default="luna", help="캐시에 기록할 해석기 이름")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--no-logprobs", action="store_true")
    args = ap.parse_args()

    key = load_key()
    report = GuardrailReport("parses", load_config()["parses"])
    corpus = pd.read_parquet(CORPUS_PATH)
    corpus = corpus[corpus["split"].isin(SPLITS)].drop_duplicates("answer_id")
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if OUT_PATH.exists():
        done = {(r["answer_id"], r["parser"]) for r in map(json.loads, OUT_PATH.open())}
    todo = corpus[[(a, args.name) not in done for a in corpus["answer_id"]]]
    if args.limit:
        todo = todo.groupby("type", group_keys=False).head(max(1, args.limit // 4))
    print(f"[{args.name} = {args.model}] {len(todo)}개 (이미 {len(done)}개)")

    def work(row):
        with httpx.Client() as client:
            return row, call(client, key, args.model, SYSTEM, user_prompt(row.attr, row.text), not args.no_logprobs)

    tokens = {"prompt_tokens": 0, "completion_tokens": 0, "reasoning_tokens": 0}
    n = 0
    with OUT_PATH.open("a") as f, ThreadPoolExecutor(args.workers) as pool:
        for row, out in pool.map(work, list(todo.itertuples())):
            value, unknown, valid = validate(row.attr, out["text"], report, f"{row.answer_id}/{args.name}")
            conf = (math.exp(out["min_logprob"]) if out["min_logprob"] is not None else 1.0) if valid else 0.0
            u = out["usage"]
            tokens["prompt_tokens"] += u.get("prompt_tokens", 0)
            tokens["completion_tokens"] += u.get("completion_tokens", 0)
            tokens["reasoning_tokens"] += (u.get("completion_tokens_details") or {}).get("reasoning_tokens", 0)
            f.write(json.dumps({"answer_id": row.answer_id, "parser": args.name, "attr": row.attr,
                                "value": value, "unknown": unknown, "confidence": conf, "valid": valid,
                                "has_logprob": out["min_logprob"] is not None,
                                "latency_ms": round(out["latency_ms"], 1), "raw": out["text"]},
                               ensure_ascii=False, default=str) + "\n")
            f.flush()
            n += 1
            if n % 200 == 0:
                print(f"  {n}/{len(todo)}", flush=True)
    print("토큰:", tokens, "| 호출", n)
    print(report.summary())


if __name__ == "__main__":
    try:
        main()
    except ApiError as e:
        raise SystemExit(f"중단: {e}") from None

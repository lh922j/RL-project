"""로컬 mlx-lm 모델 래퍼: 채팅 템플릿 적용, 생성, 토큰 logprob 수집, 지연 측정."""

from __future__ import annotations

import time
from dataclasses import dataclass
from functools import cache

import mlx.core as mx
from mlx_lm import load, stream_generate
from mlx_lm.sample_utils import make_sampler

# 역할별 모델. 생성기와 해석기는 계열을 다르게 둔다 (생성한 문장을 같은 계열이 해석하면 지나치게 쉬워진다).
MODELS = {
    "generator": "mlx-community/gemma-4-e4b-it-4bit",
    "parser_small": "mlx-community/Qwen3-1.7B-4bit",
    "parser_medium": "mlx-community/Qwen3-8B-4bit",
}


@dataclass
class Completion:
    text: str
    mean_logprob: float      # 생성 토큰 logprob 평균 (신뢰도 계산용)
    min_logprob: float
    prompt_tokens: int
    generation_tokens: int
    latency_ms: float


@cache
def get(role: str):
    return load(MODELS[role])


def chat_prompt(tokenizer, system: str, user: str) -> str:
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    # Qwen3의 사고(thinking) 모드를 끈다. 이 인자를 모르는 템플릿은 무시한다.
    return tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True,
                                         enable_thinking=False)


def complete(role: str, system: str, user: str, max_tokens: int = 128,
             temp: float = 0.0, top_p: float = 0.0) -> Completion:
    model, tokenizer = get(role)
    prompt = chat_prompt(tokenizer, system, user)
    sampler = make_sampler(temp=temp, top_p=top_p)
    start = time.perf_counter()
    text, logps, last = "", [], None
    for resp in stream_generate(model, tokenizer, prompt, max_tokens=max_tokens, sampler=sampler):
        text += resp.text
        logps.append(float(resp.logprobs[resp.token]))
        last = resp
    mx.clear_cache()
    lp = logps or [0.0]
    return Completion(
        text=text.strip(),
        mean_logprob=sum(lp) / len(lp),
        min_logprob=min(lp),
        prompt_tokens=last.prompt_tokens if last else 0,
        generation_tokens=last.generation_tokens if last else 0,
        latency_ms=(time.perf_counter() - start) * 1000,
    )

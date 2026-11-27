"""공용 fixture: LLM 없이 합성 코퍼스(정답을 그대로 말하는 답변 + 해석 캐시)로 환경을 만든다."""

import json

import pandas as pd
import pytest

import welfare_rl.env.welfare_env as W
from welfare_rl.answers.corpus import GRIDS
from welfare_rl.answers.spec import FULL_VALUES


@pytest.fixture(scope="session")
def env(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("env")
    rows, parses = [], []
    values = {a: [str(v) for v in vs] for a, vs in FULL_VALUES.items()}
    values.update({a: [str(float(v)) for v in g] for a, g in GRIDS.items()})
    for attr, vals in values.items():
        for v in vals:
            for kind in ("clean", "hard", "vague", "off"):
                aid = f"{attr}|{v}|{kind}"
                rows.append({"answer_id": aid, "split": "train", "attr": attr, "type": kind,
                             "text": v, "true_value": v})
                exact = kind in ("clean", "hard")
                for p in ("rule", "small", "medium"):
                    ok = exact and (p != "rule" or kind == "clean")  # rule은 hard를 못 읽음
                    parses.append({"answer_id": aid, "parser": p, "attr": attr,
                                   "value": v if ok else None, "unknown": not ok,
                                   "confidence": 1.0 if ok else 0.0})
    corpus = tmp / "corpus.parquet"
    pd.DataFrame(rows).to_parquet(corpus)
    parse_path = tmp / "parses.jsonl"
    parse_path.write_text("".join(json.dumps(p, ensure_ascii=False) + "\n" for p in parses))
    mp = pytest.MonkeyPatch()
    mp.setattr(W, "CORPUS_PATH", corpus)
    mp.setattr(W, "PARSES_PATH", parse_path)
    cfg = W.EnvConfig(split="train", ask_mix={"clean": 1.0}, confirm_mix={"clean": 1.0})
    e = W.WelfareEnv(cfg)
    yield e
    mp.undo()



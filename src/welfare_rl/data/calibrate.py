"""augment_priors.yaml의 보정 파라미터를 공식 통계 targets에 맞춘다.

    uv run python -m welfare_rl.data.calibrate [--write]

파라미터마다 영향을 주는 집단이 겹치지 않으므로(청년 독립가구 / 고령 1~2인 가구 / 65세 미만 / 65세 이상)
각각 독립적으로 이분 탐색한다. augment의 난수 소비는 파라미터와 무관하므로 지표가 단조롭다.
--write 를 주면 yaml의 해당 값만 치환한다 (주석 보존).
"""

from __future__ import annotations

import argparse
import copy
import re
from collections.abc import Callable

import numpy as np
import pandas as pd

from welfare_rl.data.households import (
    PERSONA_COLUMNS,
    PERSONA_DIR,
    PRIORS_PATH,
    augment,
    load_priors,
)


def metrics(out: pd.DataFrame, priors: dict) -> dict[str, float]:
    ht = priors["housing_tenure"]
    young = (out["age"] < 35) & out["family_type"].isin(ht["young_independent_types"])
    elderly = (out["age"] >= 65) & out["family_type"].isin(ht["elderly_household_types"])
    owner = out["housing_tenure"] == "자가"
    poor = out["income_pct"] < 50
    return {
        "young_owner_share": owner[young].mean(),
        "elderly_owner_share": owner[elderly].mean(),
        "poverty_rate_19_64": poor[out["age"] < 65].mean(),
        "poverty_rate_65_plus": poor[out["age"] >= 65].mean(),
    }


def bisect(f: Callable[[float], float], target: float, lo: float, hi: float,
           increasing: bool, iters: int = 30) -> float:
    for _ in range(iters):
        mid = (lo + hi) / 2
        if (f(mid) < target) == increasing:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--limit", type=int, default=50_000)
    args = ap.parse_args()

    shard = min(PERSONA_DIR.glob("*.parquet"))
    df = pd.read_parquet(shard, columns=PERSONA_COLUMNS).head(args.limit)
    base = load_priors()

    def run(setter: Callable[[dict, float], None], key: str) -> Callable[[float], float]:
        def f(x: float) -> float:
            p = copy.deepcopy(base)
            setter(p, x)
            return metrics(augment(df, p, np.random.default_rng(p["seed"])), p)[key]
        return f

    ht_t, ip_t = base["housing_tenure"]["targets"], base["income_pct"]["targets"]
    fitted = {
        "young_owner_factor": bisect(
            run(lambda p, x: p["housing_tenure"].update(young_owner_factor=x),
                "young_owner_share"), ht_t["young_owner_share"], 0.01, 3, increasing=True),
        "elderly_owner_factor": bisect(
            run(lambda p, x: p["housing_tenure"].update(elderly_owner_factor=x),
                "elderly_owner_share"), ht_t["elderly_owner_share"], 0.1, 10, increasing=True),
        "age_scale_19_64": bisect(
            run(lambda p, x: p["income_pct"]["age_scale"].update({"19-64": x}),
                "poverty_rate_19_64"), ip_t["poverty_rate_19_64"], 0.2, 5, increasing=False),
        "age_scale_65": bisect(
            run(lambda p, x: p["income_pct"]["age_scale"].update({"65+": x}),
                "poverty_rate_65_plus"), ip_t["poverty_rate_65_plus"], 0.2, 5, increasing=False),
    }
    fitted = {k: round(v, 3) for k, v in fitted.items()}

    final = copy.deepcopy(base)
    final["housing_tenure"]["young_owner_factor"] = fitted["young_owner_factor"]
    final["housing_tenure"]["elderly_owner_factor"] = fitted["elderly_owner_factor"]
    final["income_pct"]["age_scale"] = {"19-64": fitted["age_scale_19_64"],
                                        "65+": fitted["age_scale_65"]}
    achieved = metrics(augment(df, final, np.random.default_rng(final["seed"])), final)
    targets = {**ht_t, **ip_t}
    for k, v in achieved.items():
        print(f"{k:24s} target {targets[k]:.3f}  achieved {v:.3f}")
    print("fitted:", fitted)

    if args.write:
        text = PRIORS_PATH.read_text()
        text = re.sub(r"(young_owner_factor: )[\d.]+", rf"\g<1>{fitted['young_owner_factor']}",
                      text)
        text = re.sub(r"(elderly_owner_factor: )[\d.]+",
                      rf"\g<1>{fitted['elderly_owner_factor']}", text)
        text = re.sub(r'(age_scale: )\{.*\}',
                      rf'\g<1>{{"19-64": {fitted["age_scale_19_64"]}, '
                      rf'"65+": {fitted["age_scale_65"]}}}', text)
        PRIORS_PATH.write_text(text)
        print(f"→ {PRIORS_PATH} 갱신")


if __name__ == "__main__":
    main()

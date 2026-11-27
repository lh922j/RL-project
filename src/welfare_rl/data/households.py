"""페르소나 → 가구 보강.

    uv run python -m welfare_rl.data.households [--limit N]

페르소나에 없는 가구 속성(가구원 수, 자녀 나이, 점유형태, 소득)을 configs/augment_priors.yaml의
조건부 분포로 채운다. uuid 순으로 정렬한 뒤 단일 seed로 샘플링하므로 입력 행 순서와 무관하게 재현된다.

산출물: data/households/pool.parquet  (분할·자격 계산 전 전체 풀)
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from welfare_rl.data.schema import bin_series, load_attributes

PRIORS_PATH = Path("configs/augment_priors.yaml")
PERSONA_DIR = Path("data/raw/personas")
OUT_PATH = Path("data/households/pool.parquet")
REFERENCE_YEAR = 2026  # 기준중위소득·선정기준 기준연도
# 본인이 부모(또는 조부모)와 동거하는 family_type — 청년 "독립거주" 판정용
PARENT_PATTERN = r"부모|어머니|아버지|부 또는 모|조부|조모"

PERSONA_COLUMNS = ["uuid", "sex", "age", "marital_status", "family_type", "housing_type",
                   "education_level", "occupation", "province", "district",
                   "persona", "family_persona"]


def load_priors(path: Path = PRIORS_PATH) -> dict:
    return yaml.safe_load(path.read_text())


def age_band(age: np.ndarray) -> np.ndarray:
    return np.where(age < 35, "19-34", np.where(age < 65, "35-64", "65+"))


def sample_categorical(rng: np.random.Generator, probs: np.ndarray) -> np.ndarray:
    """행마다 다른 확률 벡터(probs: n×k)에서 인덱스 하나씩 샘플링."""
    probs = probs / probs.sum(axis=1, keepdims=True)
    u = rng.random(len(probs))[:, None]
    return (u > probs.cumsum(axis=1)).sum(axis=1)


def truncated_normal(rng: np.random.Generator, mean: np.ndarray, sd: float,
                     lo: float, hi: np.ndarray, tries: int = 16) -> np.ndarray:
    """[lo, hi] 절단정규분포. 기각 샘플링 후 실패한 행은 균등분포로 대체.
    후보를 고정 개수만큼 미리 뽑으므로 난수 소비량이 파라미터와 무관하다."""
    n = len(mean)
    cand = rng.normal(mean[:, None], sd, size=(n, tries))
    fallback = lo + rng.random(n) * (hi - lo)
    ok = (cand >= lo) & (cand <= hi[:, None])
    first = ok.argmax(axis=1)
    return np.where(ok.any(axis=1), cand[np.arange(n), first], fallback)


def augment(df: pd.DataFrame, priors: dict, rng: np.random.Generator) -> pd.DataFrame:
    df = df.sort_values("uuid").reset_index(drop=True)
    n = len(df)
    age = df["age"].to_numpy()

    unknown = set(df["family_type"]) - set(priors["family_types"])
    if unknown:
        raise ValueError(f"augment_priors.yaml에 없는 family_type: {sorted(unknown)}")
    comp = pd.DataFrame([priors["family_types"][t] for t in df["family_type"]]).reindex(
        columns=["spouse", "children", "grandchildren", "others", "single_parent"])
    has_spouse = comp["spouse"].fillna(0).to_numpy(dtype=int)
    has_kids = comp["children"].fillna(False).to_numpy(dtype=bool)
    has_grandkids = comp["grandchildren"].fillna(False).to_numpy(dtype=bool)
    others = comp["others"].fillna(0).to_numpy(dtype=int)

    # 자녀(손자녀) 수: 코호트별 분포. 두 분포에서 모두 뽑고 고르므로 난수 소비가 파라미터와 무관
    nc = priors["n_children"]
    young_counts = rng.choice(list(nc["young"]), size=n, p=list(nc["young"].values()))
    old_counts = rng.choice(list(nc["old"]), size=n, p=list(nc["old"].values()))
    counts = np.where(age < nc["young_cutoff_age"], young_counts, old_counts)
    n_children = np.where(has_kids, counts, 0)
    n_grandchildren = np.where(has_grandkids, counts, 0)

    # 막내 나이 = 본인 나이 − 막내 출산 시 나이. 출산 연령 평균은 출생 코호트·성별에 따라 다르다
    pa = priors["parent_age_at_youngest_birth"]
    birth_year = REFERENCE_YEAR - age
    mean_at_birth = np.clip(pa["base"] + pa["slope"] * (birth_year - 1965), pa["lo"], pa["hi"])
    mean_at_birth = mean_at_birth + pa["father_offset"] * (df["sex"] == "남자").to_numpy()
    at_birth = truncated_normal(rng, mean_at_birth, pa["sd"], pa["min"],
                                np.minimum(pa["max"], age))
    gk = priors["grandparent_age_at_youngest_grandchild"]
    at_grandbirth = truncated_normal(rng, np.full(n, gk["mean"]), gk["sd"], gk["min"],
                                     np.maximum(np.minimum(gk["max"], age), gk["min"]))

    youngest = np.full(n, np.nan)
    youngest[has_kids] = (age - at_birth).round()[has_kids]
    # 45세 미만인데 손자녀와 거주하는 이상치 페르소나가 있어 하한을 둔다
    youngest[has_grandkids] = np.maximum(age - at_grandbirth, 0).round()[has_grandkids]

    household_size = 1 + has_spouse + n_children + n_grandchildren + others

    # 취업상태: occupation 직접 유도
    employed = (df["occupation"] != "무직").to_numpy()

    # 점유형태 | 건물유형 (+ 청년 독립가구 보정)
    ht = priors["housing_tenure"]
    probs = np.array([ht["by_housing_type"][h] for h in df["housing_type"]], dtype=float)
    young_indep = (age < 35) & df["family_type"].isin(ht["young_independent_types"]).to_numpy()
    elderly_hh = (age >= 65) & df["family_type"].isin(ht["elderly_household_types"]).to_numpy()
    probs[young_indep, 0] *= ht["young_owner_factor"]
    probs[elderly_hh, 0] *= ht["elderly_owner_factor"]
    tenure = np.asarray(ht["values"], dtype=object)[sample_categorical(rng, probs)]

    # 가구소득 (기준중위소득 대비 %)
    ip = priors["income_pct"]
    band = age_band(age)
    base = np.array([ip["base_median"]["취업" if e else "미취업"][b]
                     for e, b in zip(employed, band)], dtype=float)
    p_spouse = np.where(age < 65, ip["spouse_employed_prob"]["19-64"],
                        ip["spouse_employed_prob"]["65+"])
    spouse_employed = (has_spouse == 1) & (rng.random(n) < p_spouse)
    scale = np.where(age < 65, ip["age_scale"]["19-64"], ip["age_scale"]["65+"])
    median = scale * base * (1 + ip["spouse_earner_bonus"] * spouse_employed
                             + ip["other_adult_bonus"] * others)
    income_pct = np.exp(rng.normal(np.log(median), ip["sigma"]))

    mi = priors["median_income_2026"]["values"]
    size_capped = np.minimum(household_size, max(mi))
    monthly_income = income_pct / 100 * np.array([mi[s] for s in size_capped])

    out = df.assign(
        spouse=has_spouse.astype(bool),
        spouse_employed=spouse_employed,
        n_children=n_children,
        n_grandchildren=n_grandchildren,
        n_kids=n_children + n_grandchildren,
        n_others=others,
        household_size=household_size,
        single_parent=comp["single_parent"].fillna(False).to_numpy(dtype=bool),
        lives_with_parents=df["family_type"].str.contains(PARENT_PATTERN).to_numpy(),
        youngest_child_age=youngest,
        employment=np.where(employed, "취업", "미취업"),
        housing_tenure=tenure,
        income_pct=income_pct.round(1),
        monthly_income=monthly_income.round(-3),
    )
    # 판정용 구간 라벨 (<attr>_bin)
    for attr, spec in load_attributes().items():
        if "rule_cuts" in spec:
            out[f"{attr}_bin"] = bin_series(attr, out[attr])
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None, help="앞에서 N명만 (디버그용)")
    args = ap.parse_args()

    shards = sorted(PERSONA_DIR.glob("*.parquet"))
    if not shards:
        raise SystemExit(f"{PERSONA_DIR}에 페르소나 parquet이 없습니다")
    df = pd.concat([pd.read_parquet(p, columns=PERSONA_COLUMNS) for p in shards],
                   ignore_index=True)
    if args.limit:
        df = df.head(args.limit)

    priors = load_priors()
    out = augment(df, priors, np.random.default_rng(priors["seed"]))
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    out.to_parquet(OUT_PATH, index=False)
    print(f"{len(out)}가구 → {OUT_PATH}  (샤드 {len(shards)}개)")


if __name__ == "__main__":
    main()

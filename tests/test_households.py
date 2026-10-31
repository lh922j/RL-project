import numpy as np
import pandas as pd

from welfare_rl.data.households import augment, load_priors


def make_personas() -> pd.DataFrame:
    rows = [  # uuid, age, family_type, housing_type, occupation, sex
        ("u3", 45, "배우자·자녀와 거주", "아파트", "회계 사무원", "여자"),
        ("u1", 27, "혼자 거주", "다세대주택", "무직", "남자"),
        ("u2", 72, "손자녀와 거주", "단독주택", "무직", "여자"),
        ("u4", 30, "부모와 동거", "아파트", "마케팅 전문가", "남자"),
    ]
    return pd.DataFrame(rows, columns=["uuid", "age", "family_type", "housing_type",
                                       "occupation", "sex"])


def run(df: pd.DataFrame, seed: int = 0) -> pd.DataFrame:
    return augment(df, load_priors(), np.random.default_rng(seed))


def test_household_composition_consistent():
    out = run(make_personas()).set_index("uuid")
    assert out.loc["u1", "household_size"] == 1
    assert pd.isna(out.loc["u1", "youngest_child_age"])
    assert out.loc["u1", "youngest_child_age_bin"] == "자녀없음"
    assert out.loc["u3", "household_size"] == 2 + out.loc["u3", "n_children"]
    assert out.loc["u4", "household_size"] == 3
    assert out.loc["u2", "single_parent"] and out.loc["u2", "n_grandchildren"] >= 1
    assert out.loc["u1", "employment"] == "미취업"


def test_reproducible_regardless_of_row_order():
    df = make_personas()
    a = run(df)
    b = run(df.iloc[::-1])
    pd.testing.assert_frame_equal(a, b)


def test_bins_cover_all_rows():
    out = run(make_personas())
    for col in ["age_bin", "household_size_bin", "income_pct_bin", "youngest_child_age_bin"]:
        assert out[col].notna().all(), col


def test_youngest_child_age_within_parent_age():
    df = pd.DataFrame({
        "uuid": [f"u{i}" for i in range(200)],
        "age": np.tile([19, 25, 33, 40, 70], 40),
        "family_type": np.tile(["배우자·자녀와 거주", "자녀와 거주 (한부모)",
                                "손자녀와 거주", "배우자·자녀와 거주", "손자녀와 거주"], 40),
        "housing_type": "아파트", "occupation": "무직", "sex": "여자",
    })
    out = run(df)
    ages = out["youngest_child_age"]
    assert ages.notna().all() and (ages >= 0).all()
    kids = out["n_children"] > 0
    assert (ages[kids] <= out.loc[kids, "age"] - 18).all()  # 출산 연령 하한 18세
    grand = out["n_grandchildren"] > 0
    assert (ages[grand] <= (out.loc[grand, "age"] - 45).clip(lower=0)).all()

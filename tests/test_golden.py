"""골든셋 채점 규칙 테스트 — 합성 판정 시트로 κ·조정·사용 가능 판정을 확인한다."""

import numpy as np

from welfare_rl.eval.golden import adjudicate, cohen_kappa, norm_value


def test_kappa_perfect_and_chance():
    a = np.array([1, 0, 1, 0, 1, 0], bool)
    assert cohen_kappa(a, a) == 1.0
    assert abs(cohen_kappa(a, ~a) - (-1.0)) < 1e-9


def test_norm_value_unifies_formats():
    assert norm_value("2,300,000") == "2300000"
    assert norm_value("3.0") == "3"
    assert norm_value("true") == "True"


def test_adjudication_uses_third_annotator_only_on_disagreement():
    import pandas as pd

    m = pd.DataFrame({"item_id": ["x", "y"], "det_A": [True, True], "det_B": [True, False],
                      "val_A": ["월세", "3"], "val_B": ["월세", ""], "det_C": [False, True],
                      "val_C": ["", "3"]})
    out = adjudicate(m, has_c=True)
    assert list(out["golden_det"]) == [True, True]      # x는 A·B 일치, y는 C가 결정
    assert list(out["golden_val"]) == ["월세", "3"]

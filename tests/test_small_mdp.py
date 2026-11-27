"""S1 축소판 DP의 기본 성질 회귀 테스트 (val 분할로 가볍게)."""

import pytest

from welfare_rl.agents.small_mdp import ATTRS, SmallMDP


@pytest.fixture(scope="module")
def mdp():
    return SmallMDP(split="val")


def test_bins_determine_eligibility(mdp):
    # threshold_aligned 가드레일이 보장하는 성질: 구간이 같으면 자격도 같다
    assert mdp.consistent


def test_dp_dominates_fixed_policies(mdp):
    v_star, _ = mdp.solve()
    root = (None,) * len(ATTRS)
    ask_all = mdp.policy_value(lambda s: next((ATTRS[i] for i, v in enumerate(s) if v is None),
                                              "recommend"))
    assert v_star >= ask_all - 1e-9
    assert v_star >= mdp.recommend_value(root) - 1e-9


def test_transitions_are_distributions(mdp):
    for i in range(len(ATTRS)):
        probs = [p for p, _ in mdp.transitions((None,) * len(ATTRS), i)]
        assert abs(sum(probs) - 1) < 1e-9

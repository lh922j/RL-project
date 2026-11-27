"""환경 회귀 테스트 — LLM 없이 합성 코퍼스(정답을 그대로 말하는 답변 + 완벽한 해석)로 검증한다."""

import numpy as np
import pytest

import welfare_rl.env.welfare_env as W


def test_spaces_and_mask(env):
    obs, info = env.reset(seed=0)
    assert obs.shape == (env.obs_dim,)
    mask = info["action_mask"]
    assert mask[: len(W.ATTRS)].all() and not mask[len(W.ATTRS): 2 * len(W.ATTRS)].any()
    with pytest.raises(ValueError):
        env.step(len(W.ATTRS))  # 묻지 않은 속성 재확인은 마스킹


def test_full_information_matches_ground_truth(env):
    for hid in range(0, 400, 7):
        env.reset(seed=hid, options={"household": hid})
        for k in range(len(W.ATTRS)):
            env.step(k)
        assert not np.isnan(env.service_status()).any()
        np.testing.assert_array_equal(env.recommendation(), env.E)


def test_recommend_without_questions_uses_base_rate(env):
    env.reset(seed=1)
    expected = env.data.base_rate > env.cfg.threshold
    np.testing.assert_array_equal(env.recommendation(), expected)
    _, r, term, _, _ = env.step(env.RECOMMEND)
    assert term and r <= 1.0


def test_handoff_reward(env):
    env.reset(seed=2, options={"household": 3})
    n = env.E.sum()
    _, r, term, _, _ = env.step(env.HANDOFF)
    c = env.cfg
    expected = (c.handoff_accuracy * n - (1 - c.handoff_accuracy) * c.lambda_fn * n) / max(1, n) - c.handoff_cost
    assert term and r == pytest.approx(expected)


def test_reparse_reveals_hard_answer(env):
    env.cfg.ask_mix = {"hard": 1.0}
    env.reset(seed=3, options={"household": 5})
    k = W.ATTRS.index("monthly_income")
    env.step(k)
    assert "monthly_income" not in env.estimate()           # rule은 hard를 못 읽음
    a = 2 * len(W.ATTRS) + (k * env.cfg.slots + 0) * 2 + 1  # reparse(k, 0, medium)
    _, r, *_ = env.step(a)
    assert r == -env.cfg.c_parser["medium"]
    assert env.estimate()["monthly_income"] == env.true["monthly_income"]
    env.cfg.ask_mix = {"clean": 1.0}


def test_max_turns_truncates(env):
    env.reset(seed=4)
    done = False
    for t in range(env.cfg.max_turns):
        mask = env.action_mask()
        a = next(i for i in range(env.RECOMMEND) if mask[i])
        _, _, term, trunc, _ = env.step(a)
        done = term or trunc
        if done:
            break
    assert done


def test_expected_score_equals_actual_with_full_information(env):
    for hid in range(0, 200, 13):
        env.reset(seed=hid, options={"household": hid})
        for k in range(len(W.ATTRS)):
            env.step(k)
        assert env.expected_score() == pytest.approx(env._score(env.recommendation()))


def test_handoff_ablation_masks_handoff(env):
    env.cfg.allow_handoff = False
    env.reset(seed=0)
    assert not env.action_mask()[env.HANDOFF]
    env.cfg.allow_handoff = True

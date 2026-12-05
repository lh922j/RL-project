"""평가 하네스 테스트 — baseline이 마스킹을 지키고, 합성 환경에서 기대한 성능을 내는지."""

import pytest

from welfare_rl.agents.baselines import BASELINES
from welfare_rl.eval.runner import run_episode, summarize
from welfare_rl.guardrails.core import GuardrailReport


@pytest.mark.parametrize("name", list(BASELINES))
def test_baselines_respect_mask_and_finish(env, name):
    report = GuardrailReport("agent", {"masked_action": "hard", "turn_limit": "soft",
                                       "prior_only_rec": "soft"})
    rows = [run_episode(env, BASELINES[name], h, h, report, f"{name}/{h}") for h in range(40)]
    assert report.ok
    s = summarize(rows)
    assert 0 <= s["f1"] <= 1 and s["turns"] <= env.cfg.max_turns


def test_ask_all_is_perfect_with_clean_answers(env):
    report = GuardrailReport("agent", {"masked_action": "hard", "turn_limit": "soft",
                                       "prior_only_rec": "soft"})
    rows = [run_episode(env, BASELINES["ask_all"], h, h, report, str(h)) for h in range(60)]
    s = summarize(rows)
    assert s["f1"] == 1.0 and s["prior_only_per_ep"] == 0


def test_greedy_asks_fewer_questions_than_ask_all(env):
    report = GuardrailReport("agent", {"masked_action": "hard", "turn_limit": "soft",
                                       "prior_only_rec": "soft"})
    q = {n: summarize([run_episode(env, BASELINES[n], h, h, report, str(h)) for h in range(60)])
         ["questions"] for n in ("ask_all", "greedy")}
    assert q["greedy"] < q["ask_all"]


def test_dqn_learning_step_runs(env):
    """DQN 한 번의 업데이트가 마스크를 지키며 돌아가는지 (스모크 테스트)."""
    import torch

    from welfare_rl.agents.dqn import DQNPolicy, DuelingQ, Replay, masked_argmax
    from welfare_rl.agents.macro import FlatSpace

    net = DuelingQ(env.obs_dim, env.n_actions, 32)
    buf = Replay(64, env.obs_dim, env.n_actions)
    obs, info = env.reset(seed=0)
    for _ in range(40):
        a = int(info["action_mask"].nonzero()[0][0])
        obs2, r, term, trunc, info = env.step(a)
        buf.add(obs, a, r, obs2, float(term or trunc), info["action_mask"])
        obs = obs2
        if term or trunc:
            obs, info = env.reset()
    _, _, _, s2, _, m2, _, _ = buf.sample(16)
    assert masked_argmax(net(s2), m2).shape == (16,)
    assert bool(m2[torch.arange(16), masked_argmax(net(s2), m2)].all())
    env.reset(seed=1)
    assert env.action_mask()[DQNPolicy(net, FlatSpace(env))(env)]


def test_dqn_checkpoint_roundtrip_with_safe_load(env, tmp_path):
    import torch

    from welfare_rl.agents.dqn import DuelingQ, load_policy

    net = DuelingQ(env.obs_dim, env.n_actions, 16)
    path = tmp_path / "best.pt"
    torch.save({"state_dict": net.state_dict(), "args": {"hidden": 16, "name": "t", "lr": 1e-3},
                "obs_dim": env.obs_dim, "n_actions": env.n_actions}, path)
    env.reset(seed=0)
    assert env.action_mask()[load_policy(path)(env)]


def test_nstep_returns_and_discounts():
    import numpy as np

    from welfare_rl.agents.dqn import NStep, Replay

    buf = Replay(16, 2, 3)
    ns = NStep(buf, n=3, gamma=0.5)
    m = np.ones(3, bool)
    for t, r in enumerate([1.0, 2.0, 4.0, 8.0]):
        ns.push(np.full(2, t, np.float32), t % 3, r, np.full(2, t + 1, np.float32), t == 3, m)
    # 첫 전이: 1 + 0.5·2 + 0.25·4 = 3, 부트스트랩 γ^3
    assert buf.r[0] == 3.0 and buf.g[0] == 0.125 and buf.d[0] == 0
    # 종료 직전 꼬리 전이들은 모두 done=1
    assert buf.i == 4 and buf.d[1:4].all()
    assert buf.r[3] == 8.0


def test_macro_actions_translate_to_allowed_primitives(env):
    import numpy as np

    from welfare_rl.agents.macro import MacroSpace

    space = MacroSpace(env)
    rng = np.random.default_rng(0)
    for ep in range(30):
        env.reset(seed=ep)
        done = False
        while not done:
            m = space.mask(env)
            assert m[4]  # 추천은 항상 가능
            assert space.obs(env).shape == (space.obs_dim,)
            a = int(rng.choice(np.flatnonzero(m)))
            prim = space.to_primitive(env, a)
            assert env.action_mask()[prim], (a, env.decode(prim))
            _, _, term, trunc, _ = env.step(prim)
            done = term or trunc


def test_loaded_no_handoff_policy_never_hands_off(env, tmp_path):
    import torch

    from welfare_rl.agents.dqn import DuelingQ, load_policy
    from welfare_rl.agents.macro import MacroSpace

    space = MacroSpace(env)
    net = DuelingQ(space.obs_dim, space.n, 8)
    with torch.no_grad():
        net.value.bias.fill_(0.0)
        net.adv.bias.copy_(torch.tensor([0, 0, 0, 0, 0, 100.0]))  # 이관을 강하게 선호하도록
    path = tmp_path / "noho.pt"
    torch.save({"state_dict": net.state_dict(), "obs_dim": space.obs_dim, "n_actions": space.n,
                "args": {"hidden": 8, "space": "macro", "no_handoff": True}}, path)
    policy = load_policy(path)
    env.reset(seed=0)
    assert env.action_mask()[env.HANDOFF]           # 환경은 이관을 허용하지만
    assert policy(env) != env.HANDOFF                # 정책은 학습 제약을 지킨다


def test_cascade_default_steps_match_threshold(env):
    """make_cascade의 기본 순서는 기존 threshold와 행동이 같아야 한다 (튜닝 격자가 기존 baseline을 포함)."""
    from welfare_rl.agents.baselines import make_cascade, make_threshold

    env.cfg.ask_mix = {"clean": 0.4, "hard": 0.3, "vague": 0.2, "off": 0.1}
    for aware in (False, True):
        a, b = make_threshold(0.8, aware), make_cascade(0.8, ("small", "medium", "confirm"), aware)
        for h in range(40):
            env.reset(seed=h, options={"household": h})
            done = False
            while not done:
                act = a(env)
                assert act == b(env)
                _, _, term, trunc, _ = env.step(act)
                done = term or trunc
    env.cfg.ask_mix = {"clean": 1.0}


def test_replay_checker_rejects_any_mismatch():
    import pytest

    from welfare_rl.eval.replay import CHECK_KEYS, ReplayMismatch, make_checker

    ref = dict.fromkeys(CHECK_KEYS, 1)
    check = make_checker({"p": [ref]})
    check("p", 0, dict(ref))
    with pytest.raises(ReplayMismatch):
        check("p", 0, {**ref, "return": 1.0000001})


def test_template_verdicts_and_wording():
    from welfare_rl.eval.template_analysis import judge, wording

    assert judge([0.3, 0.4, 0.35, 0.3, 0.45])[0] == "우세"
    assert judge([0.1, -0.2, 0.05, -0.1, 0.15])[0] == "동률"
    assert judge([-0.3, -0.4, -0.35, -0.3, -0.45])[0] == "열세"
    rows = [{"verdict": "우세", "diff": 0.4}, {"verdict": "동률", "diff": 0.0},
            {"verdict": "표본 부족", "diff": None}]
    assert wording(rows).startswith("RL이 지지 않았다 (2개 중 우세 1, 동률 1")
    assert wording(rows[:1]).startswith("모든 틀에서 RL이 높았다")
    assert wording([*rows, {"verdict": "열세", "diff": -0.2}]).startswith("틀에 따라 갈린다")


def test_episode_table_and_template_analysis_end_to_end(env):
    import numpy as np

    from welfare_rl.agents.baselines import BASELINES
    from welfare_rl.eval.episodes import episode_table
    from welfare_rl.eval.template_analysis import analyze, render

    report = GuardrailReport("agent", {"masked_action": "hard", "turn_limit": "soft",
                                       "prior_only_rec": "soft"})
    tpl = {aid: f"slot|{aid.split('|')[0]}|normal|{len(aid) % 2}" for aid in env.data.text}
    hh = np.arange(150)
    rl_runs = [f"rl_s{s}" for s in range(5)]
    policies = {"threshold": BASELINES["threshold"], **dict.fromkeys(rl_runs, BASELINES["greedy"])}
    df = episode_table(env, policies, hh, hh, report, tpl)
    assert len(df) == 150 * 6 and {"tpl_age", "type_age", "n_clean", "return"} <= set(df.columns)
    result = analyze(df, rl_runs, ["threshold"])
    text = render(result, "합성")
    assert "vs threshold" in text and result["robustness"]["rl"]["n_templates"] > 0


def test_confirm_cost_rule_grid_and_level_verdict():
    from welfare_rl.eval.confirm_cost import level_verdict, rule_grid, spec

    grid = rule_grid(spec()["rule_search_space"])
    assert len(grid) == 121                                   # 재확인 포함 96 + 재확인 없음 24 + 보강 없음 1
    assert sum(not g["steps"] for g in grid) == 1
    assert any(g["steps"] == ("small", "medium") for g in grid)   # LLM 해석기를 쓰는 규칙 포함
    rows = [{"verdict": "우세"}] * 8 + [{"verdict": "동률"}] * 3 + [{"verdict": "열세"}] + [{"verdict": "표본 부족"}]
    assert level_verdict([0.05, 0.2], rows)["label"] == "rl_wins"       # 12개 중 8개 우세 = 2/3
    assert level_verdict([-0.01, 0.2], rows)["label"] == "unclear"      # 구간이 0 포함
    flipped = [{"verdict": {"우세": "열세", "열세": "우세"}.get(r["verdict"], r["verdict"])} for r in rows]
    assert level_verdict([-0.2, -0.05], flipped)["label"] == "rule_wins"
    assert level_verdict([0.05, 0.2], rows[4:])["label"] == "unclear"   # 우세가 2/3 미만


def test_cascade_max_reasks_limits_confirms(env):
    from welfare_rl.agents.baselines import make_cascade

    env.cfg.ask_mix = {"vague": 1.0}
    env.cfg.confirm_mix = {"vague": 1.0}     # 합성 환경에서 vague는 어떤 해석기도 못 읽는다
    counts = {}
    for cap in (1, 2):
        policy = make_cascade(0.3, ("confirm",), False, cap)
        report = GuardrailReport("agent", {"masked_action": "hard", "turn_limit": "soft",
                                           "prior_only_rec": "soft"})
        rows = [run_episode(env, policy, h, h, report, str(h), capture=True) for h in range(20)]
        counts[cap] = max(sum(sl["attr"] == a for sl in r["slots"]) for r in rows
                          for a in ("monthly_income", "age"))
    env.cfg.ask_mix = {"clean": 1.0}
    env.cfg.confirm_mix = {"clean": 1.0}
    assert counts == {1: 2, 2: 3}            # 답변 슬롯 수 = 첫 질문 1 + 재확인 상한


def test_macro_reask_uses_only_macro_primitives(env):
    """손으로 쓴 매크로 정책이 고르는 행동은 항상 매크로 공간의 어떤 행동으로 번역되는 행동이어야 한다."""
    from welfare_rl.agents.macro import MacroSpace, make_macro_reask

    env.cfg.ask_mix = {"clean": 0.5, "vague": 0.5}
    space, policy = MacroSpace(env), make_macro_reask(0.3)
    for h in range(30):
        env.reset(seed=h, options={"household": h})
        done = False
        while not done:
            a = policy(env)
            allowed = {space.to_primitive(env, i) for i in (0, 3, 4) if space.mask(env)[i]}
            assert a in allowed
            _, _, term, trunc, _ = env.step(a)
            done = term or trunc
    env.cfg.ask_mix = {"clean": 1.0}

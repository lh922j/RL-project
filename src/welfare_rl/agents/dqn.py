"""Double + Dueling DQN, invalid action masking.

    uv run python -m welfare_rl.agents.dqn --steps 200000 --name dqn_s0 --seed 0

- 마스킹된 행동은 Q를 -inf로 두어 탐욕 선택·타깃 계산에서 제외한다.
- eval_every 스텝마다 val에서 평가 러너로 탐욕 정책을 평가하고, 최고 성능 체크포인트를 저장한다.
- patience 번 연속 개선이 없으면 조기 종료한다. TD loss는 발산 감지에만 쓴다.
산출물: runs/dqn/<name>/{best.pt, log.jsonl}
"""

from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from torch import nn

from welfare_rl.agents.macro import SPACES
from welfare_rl.env.welfare_env import EnvConfig, EnvData, WelfareEnv
from welfare_rl.eval.runner import run_episode, summarize
from welfare_rl.guardrails.core import GuardrailReport

RUNS = Path("runs/dqn")
NEG = -1e9


class DuelingQ(nn.Module):
    def __init__(self, obs_dim: int, n_actions: int, hidden: int = 256):
        super().__init__()
        self.body = nn.Sequential(nn.Linear(obs_dim, hidden), nn.ReLU(),
                                  nn.Linear(hidden, hidden), nn.ReLU())
        self.value = nn.Linear(hidden, 1)
        self.adv = nn.Linear(hidden, n_actions)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        h = self.body(x)
        a = self.adv(h)
        return self.value(h) + a - a.mean(dim=1, keepdim=True)


class Replay:
    def __init__(self, size: int, obs_dim: int, n_actions: int):
        self.size, self.i, self.full = size, 0, False
        self.s = np.zeros((size, obs_dim), np.float32)
        self.s2 = np.zeros((size, obs_dim), np.float32)
        self.a = np.zeros(size, np.int64)
        self.r = np.zeros(size, np.float32)
        self.d = np.zeros(size, np.float32)
        self.g = np.ones(size, np.float32)       # 부트스트랩 할인율 γ^k (n-step)
        self.m2 = np.zeros((size, n_actions), bool)
        self.m = np.ones((size, n_actions), bool)    # 상태 s의 유효 행동 (마진 손실용)

    def add(self, s, a, r, s2, d, m2, g=1.0, m=None):
        self.s[self.i], self.a[self.i], self.r[self.i] = s, a, r
        if m is not None:
            self.m[self.i] = m
        self.s2[self.i], self.d[self.i], self.m2[self.i], self.g[self.i] = s2, d, m2, g
        self.i = (self.i + 1) % self.size
        self.full |= self.i == 0

    def sample(self, n: int):
        idx = np.random.randint(0, self.size if self.full else self.i, n)
        return (torch.from_numpy(self.s[idx]), torch.from_numpy(self.a[idx]),
                torch.from_numpy(self.r[idx]), torch.from_numpy(self.s2[idx]),
                torch.from_numpy(self.d[idx]), torch.from_numpy(self.m2[idx]),
                torch.from_numpy(self.g[idx]), torch.from_numpy(self.m[idx]))


class NStep:
    """n-step return 누적기: (s, a, r_t + γ r_{t+1} + … , s_{t+n}, γ^n)을 replay에 넣는다."""

    def __init__(self, buf: Replay, n: int, gamma: float):
        self.buf, self.n, self.gamma, self.q = buf, n, gamma, []

    def push(self, s, a, r, s2, done, m2, m=None):
        self.q.append((s, a, r, m))
        if len(self.q) >= self.n:
            self._emit(s2, done, m2)
        if done:
            while self.q:
                self._emit(s2, done, m2)

    def _emit(self, s2, done, m2):
        R = sum(self.gamma ** k * r for k, (_, _, r, _) in enumerate(self.q))
        s0, a0, _, m0 = self.q.pop(0)
        self.buf.add(s0, a0, R, s2, float(done), m2, self.gamma ** (len(self.q) + 1), m0)


def prefill(env: WelfareEnv, policies: list, steps: int, eps: float, nstep: NStep,
            scale: float, seed: int) -> None:
    """시연 데이터: baseline 정책에 ε 무작위를 섞어 돌린 전이를 replay에 미리 채운다 (DQfD 방식)."""
    rng = np.random.default_rng(seed)
    done, t = True, 0
    while t < steps:
        if done:
            policy = policies[rng.integers(len(policies))]
            obs, info = env.reset(seed=int(rng.integers(1 << 31)))
        mask = env.action_mask()
        a = int(rng.choice(np.flatnonzero(mask))) if rng.random() < eps else policy(env)
        obs2, r, term, trunc, info = env.step(a)
        done = term or trunc
        nstep.push(obs, a, r * scale, obs2, done, info["action_mask"])
        obs, t = obs2, t + 1


def macro_teacher(tau: float = 0.3):
    """macro_reask와 같은 결정을 매크로 행동 번호로 돌려준다 (0 ask_next, 3 confirm, 4 recommend)."""
    from welfare_rl.agents.baselines import next_question
    from welfare_rl.agents.macro import best_parse, focus_attr

    def teacher(env: WelfareEnv) -> int:
        f = focus_attr(env)
        if f is not None and len(env.slots[f]) < env.cfg.slots:
            key, conf = best_parse(env.slots[f][-1])
            if key is None or conf < tau:
                return 3
        return 0 if next_question(env) is not None else 4

    return teacher


def prefill_macro(env: WelfareEnv, space, steps: int, nstep: NStep, scale: float, seed: int,
                  tau: float = 0.3) -> None:
    """매크로 행동 공간의 순수 시연(무작위를 섞지 않음)을 버퍼에 채운다. 에피소드 단위로 끝낸다."""
    rng = np.random.default_rng(seed)
    teacher, t = macro_teacher(tau), 0
    while t < steps:
        env.reset(seed=int(rng.integers(1 << 31)))
        done = False
        while not done:
            obs, mask = space.obs(env), space.mask(env)
            a = teacher(env)
            _, r, term, trunc, _ = env.step(space.to_primitive(env, a))
            done = term or trunc
            nstep.push(obs, a, r * scale, space.obs(env), done, space.mask(env), mask)
            t += 1


def masked_argmax(q: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
    return q.masked_fill(~mask, NEG).argmax(dim=1)


class DQNPolicy:
    """평가 러너용 탐욕 정책. 행동 공간(평면·매크로)의 행동을 환경의 기본 행동으로 번역한다."""

    def __init__(self, net: DuelingQ, space, allow_handoff: bool = True):
        self.net, self.space, self.allow_handoff = net.eval(), space, allow_handoff

    @torch.no_grad()
    def __call__(self, env: WelfareEnv) -> int:
        obs = torch.from_numpy(self.space.obs(env)).unsqueeze(0)
        m = self.space.mask(env)
        if not self.allow_handoff:  # 학습 때 잠근 행동은 평가 환경 설정과 무관하게 잠근다
            m = m.copy()
            m[-1] = False  # 평면·매크로 모두 이관이 마지막 행동
        mask = torch.from_numpy(m).unsqueeze(0)
        return self.space.to_primitive(env, int(masked_argmax(self.net(obs), mask)[0]))


def evaluate_val(net: DuelingQ, space, env: WelfareEnv, n: int, seed: int) -> dict:
    rng = np.random.default_rng(seed)
    hh = rng.choice(len(env.data.truth), size=min(n, len(env.data.truth)), replace=False)
    report = GuardrailReport("agent", {"masked_action": "hard", "turn_limit": "soft",
                                       "prior_only_rec": "soft"})
    policy = DQNPolicy(net, space, allow_handoff=env.cfg.allow_handoff)
    rows = [run_episode(env, policy, int(h), int(h), report, f"dqn/{h}") for h in hh]
    net.train()
    return summarize(rows)


def train(args) -> dict:
    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    common = {"lambda_fn": args.lambda_fn, "allow_handoff": not args.no_handoff,
              "handoff_cost": args.handoff_cost, "c_confirm": args.c_confirm}
    env = WelfareEnv(EnvConfig(split="train", **common))
    val_env = WelfareEnv(EnvConfig(split="val", **common), EnvData("val"))

    space = SPACES[args.space](env)
    net = DuelingQ(space.obs_dim, space.n, args.hidden)
    target = DuelingQ(space.obs_dim, space.n, args.hidden)
    target.load_state_dict(net.state_dict())
    opt = torch.optim.Adam(net.parameters(), lr=args.lr)
    buf = Replay(args.buffer, space.obs_dim, space.n)
    nstep = NStep(buf, args.nstep, args.gamma)
    demo = None
    if args.demo_macro_steps:
        if args.space != "macro":
            raise SystemExit("--demo-macro-steps 는 --space macro 에서만 쓸 수 있습니다")
        demo = Replay(args.demo_macro_steps + 64, space.obs_dim, space.n)
        prefill_macro(env, space, args.demo_macro_steps, NStep(demo, args.nstep, args.gamma),
                      args.reward_scale, args.seed + 7919)
        print(f"매크로 시연 전이 {demo.i}개를 고정 버퍼에 채움 (배치 비율 {args.demo_ratio}, 마진 {args.margin})")

    def learn(only_demo: bool = False) -> float:
        n_demo = args.batch if only_demo else (int(args.batch * args.demo_ratio) if demo is not None else 0)
        parts = []
        if n_demo:
            parts.append(demo.sample(n_demo))
        if args.batch - n_demo:
            parts.append(buf.sample(args.batch - n_demo))
        s, a_b, r_b, s2, d, m2, g, m = (torch.cat(x) for x in zip(*parts))
        with torch.no_grad():  # Double DQN: 온라인망으로 선택, 타깃망으로 평가
            a2 = masked_argmax(net(s2), m2)
            q2 = target(s2).gather(1, a2.unsqueeze(1)).squeeze(1)
            y = r_b + g * (1 - d) * q2
        q_all = net(s)
        q = q_all.gather(1, a_b.unsqueeze(1)).squeeze(1)
        loss = F.smooth_l1_loss(q, y)
        if n_demo and args.margin > 0:  # 큰 마진 지도 손실 (DQfD): 시연 행동의 Q가 다른 유효 행동보다 마진만큼 높게
            qd = q_all[:n_demo].masked_fill(~m[:n_demo], NEG)
            qd = qd + args.margin * (1 - F.one_hot(a_b[:n_demo], space.n).float())
            loss = loss + args.margin_weight * (qd.max(dim=1).values - q[:n_demo]).mean()
        opt.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(), 10.0)
        opt.step()
        with torch.no_grad():  # Polyak 타깃 갱신
            for p, tp in zip(net.parameters(), target.parameters()):
                tp.mul_(1 - args.tau).add_(args.tau * p)
        return loss.item()

    if args.demo_steps and args.space != "flat":
        raise SystemExit("시연 데이터는 평면 행동으로 기록되므로 --space flat 에서만 쓸 수 있습니다")
    if args.demo_steps:
        from welfare_rl.agents.baselines import BASELINES
        teachers = [BASELINES[n] for n in args.demo_policies.split(",")]
        prefill(env, teachers, args.demo_steps, 0.1, nstep, args.reward_scale, args.seed)
        nstep.q.clear()  # 시연 수집이 에피소드 중간에서 끝났으면 남은 전이를 버린다 (에피소드 경계 섞임 방지)
        print(f"시연 전이 {args.demo_steps}개로 replay 채움 ({args.demo_policies})")

    out = RUNS / args.name
    out.mkdir(parents=True, exist_ok=True)
    log = (out / "log.jsonl").open("w")
    best, bad_evals, losses = -np.inf, 0, []
    for _ in range(args.demo_pretrain if demo is not None else 0):  # 상호작용 전에 시연만으로 사전학습
        learn(only_demo=True)
    env.reset(seed=args.seed)
    obs, mask = space.obs(env), space.mask(env)
    ep_ret, ep_rets, t0 = 0.0, [], time.time()

    for step in range(1, args.steps + 1):
        eps = max(args.eps_end, args.eps_start - step / args.eps_decay * (args.eps_start - args.eps_end))
        if random.random() < eps:
            a = int(np.random.choice(np.flatnonzero(mask)))
        else:
            with torch.no_grad():
                q = net(torch.from_numpy(obs).unsqueeze(0))
                a = int(masked_argmax(q, torch.from_numpy(mask).unsqueeze(0))[0])
        _, r, term, trunc, _ = env.step(space.to_primitive(env, a))
        obs2, mask2 = space.obs(env), space.mask(env)
        nstep.push(obs, a, r * args.reward_scale, obs2, term or trunc, mask2, mask)  # 상수 배: 최적 정책 불변
        ep_ret += r
        if term or trunc:
            ep_rets.append(ep_ret)
            ep_ret = 0.0
            env.reset()
            obs, mask = space.obs(env), space.mask(env)
        else:
            obs, mask = obs2, mask2

        if step >= args.learn_start:
            losses.append(learn())

        if step % args.eval_every == 0:
            s_val = evaluate_val(net, space, val_env, args.eval_episodes, seed=1234)
            rec = {"step": step, "eps": round(eps, 3), "train_return": round(float(np.mean(ep_rets[-200:] or [0])), 4),
                   "td_loss": round(float(np.mean(losses[-1000:] or [0])), 5),
                   "sps": round(step / (time.time() - t0), 1), "val": s_val}
            log.write(json.dumps(rec, ensure_ascii=False) + "\n")
            log.flush()
            print(f"step {step:>7} eps {eps:.2f} train {rec['train_return']:+.3f} "
                  f"val {s_val['return']:+.3f} f1 {s_val['f1']:.3f} q {s_val['questions']:.1f} "
                  f"loss {rec['td_loss']:.4f} {rec['sps']}sps")
            if not np.isfinite(rec["td_loss"]) or rec["td_loss"] > 1e3:
                print("TD loss 발산 → 중단")
                break
            if s_val["return"] > best + 1e-4:
                best, bad_evals = s_val["return"], 0
                torch.save({"state_dict": net.state_dict(), "args": vars(args),
                            "obs_dim": space.obs_dim, "n_actions": space.n},
                           out / "best.pt")
            else:
                bad_evals += 1
                if bad_evals >= args.patience:
                    print(f"{args.patience}회 연속 개선 없음 → 조기 종료")
                    break
    if args.save_last:  # 고정 스텝의 마지막 체크포인트 (val로 고르지 않는 실험용)
        torch.save({"state_dict": net.state_dict(), "args": vars(args),
                    "obs_dim": space.obs_dim, "n_actions": space.n}, out / "last.pt")
    log.close()
    return {"best_val_return": best}


class _SpaceProxy:
    """로드 시점에는 환경이 없으므로, 처음 호출될 때 환경으로 행동 공간을 만든다."""

    def __init__(self, cls):
        self.cls, self.impl = cls, None

    def _get(self, env):
        if self.impl is None:
            self.impl = self.cls(env)
        return self.impl

    def obs(self, env):
        return self._get(env).obs(env)

    def mask(self, env):
        return self._get(env).mask(env)

    def to_primitive(self, env, a):
        return self._get(env).to_primitive(env, a)


def load_policy(path: Path) -> DQNPolicy:
    ck = torch.load(path, weights_only=True)  # 텐서·기본 자료형만 저장하므로 안전한 로드
    net = DuelingQ(ck["obs_dim"], ck["n_actions"], ck["args"]["hidden"])
    net.load_state_dict(ck["state_dict"])
    space_cls = SPACES[ck["args"].get("space", "flat")]
    return DQNPolicy(net, _SpaceProxy(space_cls), allow_handoff=not ck["args"].get("no_handoff", False))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="dqn")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--steps", type=int, default=200_000)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--gamma", type=float, default=0.99)
    ap.add_argument("--batch", type=int, default=128)
    ap.add_argument("--buffer", type=int, default=100_000)
    ap.add_argument("--hidden", type=int, default=256)
    ap.add_argument("--tau", type=float, default=0.005)
    ap.add_argument("--eps-end", type=float, default=0.05)
    ap.add_argument("--eps-decay", type=int, default=60_000)
    ap.add_argument("--learn-start", type=int, default=2_000)
    ap.add_argument("--eval-every", type=int, default=10_000)
    ap.add_argument("--eval-episodes", type=int, default=300)
    ap.add_argument("--patience", type=int, default=6)
    ap.add_argument("--lambda-fn", type=float, default=2.0)
    ap.add_argument("--reward-scale", type=float, default=0.25)
    ap.add_argument("--nstep", type=int, default=3)
    ap.add_argument("--space", choices=list(SPACES), default="flat", help="행동 공간")
    ap.add_argument("--no-handoff", action="store_true", help="ablation: 이관 행동 금지")
    ap.add_argument("--handoff-cost", type=float, default=1.5)
    ap.add_argument("--c-confirm", type=float, default=0.04, help="재확인 비용")
    ap.add_argument("--save-last", action="store_true", help="마지막 체크포인트를 last.pt로 저장")
    ap.add_argument("--demo-steps", type=int, default=0, help="시연 전이 수 (0이면 사용 안 함)")
    ap.add_argument("--demo-policies", default="greedy_medium,threshold")
    ap.add_argument("--demo-macro-steps", type=int, default=0, help="매크로 교사(macro_reask) 시연 전이 수 — 고정 버퍼")
    ap.add_argument("--demo-ratio", type=float, default=0.25, help="배치 중 시연 비율")
    ap.add_argument("--demo-pretrain", type=int, default=0, help="시연만으로 사전학습하는 갱신 횟수")
    ap.add_argument("--margin", type=float, default=0.0, help="큰 마진 지도 손실의 마진 (0이면 끔)")
    ap.add_argument("--margin-weight", type=float, default=1.0)
    ap.add_argument("--eps-start", type=float, default=1.0)
    print(train(ap.parse_args()))


if __name__ == "__main__":
    main()

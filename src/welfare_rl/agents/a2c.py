"""Actor-Critic (정책 경사 + 가치 기준선, GAE), invalid action masking — 매크로 행동 공간.

    uv run python -m welfare_rl.agents.a2c --name ext_a1_s0 --seed 0
    uv run python -m welfare_rl.agents.a2c --name ext_a2_s0 --seed 0 --bc-steps 20000   # 시연 행동 복제 뒤 미세조정

- 정책은 마스킹한 로짓의 범주형 분포. 무효 행동의 로짓은 -inf로 둔다.
- 완결된 에피소드를 rollout 스텝만큼 모아 한 번 갱신한다 (on-policy). 이점은 GAE(λ)로 추정한다.
- 평가 정책은 확률이 가장 큰 행동을 고른다.
산출물: runs/dqn/<name>/{last.pt, log.jsonl}  (평가 코드가 같은 폴더 규칙을 쓰도록 runs/dqn 아래에 둔다)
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

from welfare_rl.agents.dqn import NEG, RUNS, _SpaceProxy, macro_teacher
from welfare_rl.agents.macro import MacroSpace
from welfare_rl.env.welfare_env import EnvConfig, EnvData, WelfareEnv
from welfare_rl.eval.runner import run_episode, summarize
from welfare_rl.guardrails.core import GuardrailReport


class ActorCritic(nn.Module):
    def __init__(self, obs_dim: int, n_actions: int, hidden: int = 256):
        super().__init__()
        self.body = nn.Sequential(nn.Linear(obs_dim, hidden), nn.Tanh(),
                                  nn.Linear(hidden, hidden), nn.Tanh())
        self.pi = nn.Linear(hidden, n_actions)
        self.v = nn.Linear(hidden, 1)

    def forward(self, x: torch.Tensor, mask: torch.Tensor):
        h = self.body(x)
        return self.pi(h).masked_fill(~mask, NEG), self.v(h).squeeze(-1)


class ACPolicy:
    """평가 러너용: 확률이 가장 큰 유효 행동."""

    def __init__(self, net: ActorCritic, space):
        self.net, self.space = net.eval(), space

    @torch.no_grad()
    def __call__(self, env: WelfareEnv) -> int:
        obs = torch.from_numpy(self.space.obs(env)).unsqueeze(0)
        m = self.space.mask(env).copy()
        m[-1] = False                                     # 이관 금지 설정으로만 학습한다
        logits, _ = self.net(obs, torch.from_numpy(m).unsqueeze(0))
        return self.space.to_primitive(env, int(logits.argmax(dim=1)[0]))


def load_policy(path: Path) -> ACPolicy:
    ck = torch.load(path, weights_only=True)
    net = ActorCritic(ck["obs_dim"], ck["n_actions"], ck["args"]["hidden"])
    net.load_state_dict(ck["state_dict"])
    return ACPolicy(net, _SpaceProxy(MacroSpace))


def evaluate_val(net: ActorCritic, space, env: WelfareEnv, n: int, seed: int) -> dict:
    rng = np.random.default_rng(seed)
    hh = rng.choice(len(env.data.truth), size=min(n, len(env.data.truth)), replace=False)
    report = GuardrailReport("agent", {"masked_action": "hard", "turn_limit": "soft", "prior_only_rec": "soft"})
    rows = [run_episode(env, ACPolicy(net, space), int(h), int(h), report, f"a2c/{h}") for h in hh]
    net.train()
    return summarize(rows)


def collect_demo(env: WelfareEnv, space, steps: int, scale: float, gamma: float, seed: int):
    """교사(macro_reask) 시연: (관측, 마스크, 행동, 할인 리턴)."""
    rng = np.random.default_rng(seed)
    teacher = macro_teacher()
    S, M, A, G = [], [], [], []
    while len(S) < steps:
        env.reset(seed=int(rng.integers(1 << 31)))
        rs, done = [], False
        while not done:
            S.append(space.obs(env))
            M.append(space.mask(env))
            a = teacher(env)
            A.append(a)
            _, r, term, trunc, _ = env.step(space.to_primitive(env, a))
            rs.append(r * scale)
            done = term or trunc
        g, out = 0.0, []
        for r in reversed(rs):
            g = r + gamma * g
            out.append(g)
        G.extend(reversed(out))
    t = lambda x, dt: torch.from_numpy(np.asarray(x, dtype=dt))
    return t(S, np.float32), t(M, bool), t(A, np.int64), t(G, np.float32)


def train(args) -> None:
    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    common = {"allow_handoff": False, "c_confirm": args.c_confirm}
    env = WelfareEnv(EnvConfig(split="train", **common))
    val_env = WelfareEnv(EnvConfig(split="val", **common), EnvData("val"))
    space = MacroSpace(env)
    net = ActorCritic(space.obs_dim, space.n, args.hidden)
    opt = torch.optim.Adam(net.parameters(), lr=args.lr)
    out = RUNS / args.name
    out.mkdir(parents=True, exist_ok=True)
    log = (out / "log.jsonl").open("w")

    if args.bc_steps:                                      # 행동 복제 사전학습 (정책: 교차 엔트로피, 가치: 시연 리턴)
        S, M, A, G = collect_demo(env, space, args.bc_steps, args.reward_scale, args.gamma, args.seed + 7919)
        bc_opt = torch.optim.Adam(net.parameters(), lr=1e-3)
        for _ in range(args.bc_updates):
            idx = torch.randint(0, len(S), (256,))
            logits, v = net(S[idx], M[idx])
            loss = F.cross_entropy(logits, A[idx], label_smoothing=0.1) + 0.5 * F.mse_loss(v, G[idx])
            bc_opt.zero_grad()
            loss.backward()
            bc_opt.step()
        with torch.no_grad():
            acc = (net(S, M)[0].argmax(1) == A).float().mean().item()
        print(f"행동 복제: 시연 {len(S)}개, 교사 일치율 {acc:.3f}", flush=True)

    def save(name: str) -> None:
        torch.save({"state_dict": net.state_dict(), "args": vars(args), "algo": "a2c",
                    "obs_dim": space.obs_dim, "n_actions": space.n}, out / name)

    step, next_eval, t0 = 0, args.eval_every, time.time()
    env.reset(seed=args.seed)
    while step < args.steps:
        S, M, A, R, D = [], [], [], [], []
        while len(S) < args.rollout or not D[-1]:          # 에피소드 경계에서 끊는다
            if D and D[-1]:
                env.reset()
            obs, mask = space.obs(env), space.mask(env).copy()
            mask[-1] = False
            with torch.no_grad():
                logits, _ = net(torch.from_numpy(obs).unsqueeze(0), torch.from_numpy(mask).unsqueeze(0))
                a = int(torch.distributions.Categorical(logits=logits).sample()[0])
            _, r, term, trunc, _ = env.step(space.to_primitive(env, a))
            S.append(obs); M.append(mask); A.append(a); R.append(r * args.reward_scale); D.append(term or trunc)
        env.reset()
        step += len(S)
        s = torch.from_numpy(np.asarray(S, np.float32))
        m = torch.from_numpy(np.asarray(M, bool))
        a = torch.tensor(A)
        logits, v = net(s, m)
        with torch.no_grad():                              # GAE(λ): 에피소드 끝에서 가치 0
            vals = v.detach().numpy()
            adv, last = np.zeros(len(S), np.float32), 0.0
            for t in reversed(range(len(S))):
                nxt = 0.0 if D[t] else vals[t + 1]
                delta = R[t] + args.gamma * nxt - vals[t]
                last = delta + args.gamma * args.lam * (0.0 if D[t] else last)
                adv[t] = last
            ret = torch.from_numpy(adv + vals)
            adv_t = torch.from_numpy(adv)
            adv_t = (adv_t - adv_t.mean()) / (adv_t.std() + 1e-8)
        dist = torch.distributions.Categorical(logits=logits)
        loss = (-(dist.log_prob(a) * adv_t).mean() + args.vf_coef * F.mse_loss(v, ret)
                - args.ent_coef * dist.entropy().mean())
        opt.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(), 0.5)
        opt.step()
        ep_total = float(np.sum(R)) / args.reward_scale / max(1, int(np.sum(D)))

        if step >= next_eval or step >= args.steps:
            next_eval += args.eval_every
            s_val = evaluate_val(net, space, val_env, args.eval_episodes, seed=1234)
            rec = {"step": step, "train_return": round(ep_total, 4), "entropy": round(dist.entropy().mean().item(), 4),
                   "sps": round(step / (time.time() - t0), 1), "val": s_val}
            log.write(json.dumps(rec, ensure_ascii=False) + "\n")
            log.flush()
            print(f"step {step:>7} train {ep_total:+.3f} val {s_val['return']:+.3f} f1 {s_val['f1']:.3f} "
                  f"q {s_val['questions']:.1f} ent {rec['entropy']:.3f} {rec['sps']}sps", flush=True)
    save("last.pt")
    log.close()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="a2c")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--steps", type=int, default=200_000)
    ap.add_argument("--lr", type=float, default=5e-4)
    ap.add_argument("--gamma", type=float, default=0.99)
    ap.add_argument("--lam", type=float, default=0.95)
    ap.add_argument("--rollout", type=int, default=64)
    ap.add_argument("--hidden", type=int, default=256)
    ap.add_argument("--vf-coef", type=float, default=0.5)
    ap.add_argument("--ent-coef", type=float, default=0.01)
    ap.add_argument("--reward-scale", type=float, default=0.25)
    ap.add_argument("--c-confirm", type=float, default=0.04)
    ap.add_argument("--eval-every", type=int, default=50_000)
    ap.add_argument("--eval-episodes", type=int, default=200)
    ap.add_argument("--bc-steps", type=int, default=0, help="행동 복제에 쓸 시연 전이 수 (0이면 처음부터 학습)")
    ap.add_argument("--bc-updates", type=int, default=3000)
    train(ap.parse_args())


if __name__ == "__main__":
    main()

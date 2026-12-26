"""D. Bounded reinforcement-learning attempt (decision D15): the DDPG of ``control/rl`` with the same
network and the same ±10 % limit as B, stopped by the clock. SIMULATED."""

from __future__ import annotations

import time

import numpy as np

from driveflow.twin.control.foc import FocController, FocParams
from driveflow.twin.control.residual import LIMIT, default_in_scale
from driveflow.twin.plant.twin_plant import PERIOD_S, TwinPlant


def make_agent(cfg: dict, seed: int):
    """The repository's agent; its actor is replaced by B's network (linear output clipped to ±1, zero
    start) and its critic keeps a wider one, because only the actor goes to the ISR."""
    import keras

    from driveflow.control.rl.ddpg import DDPGAgent, DDPGConfig

    agent = DDPGAgent(6, [-1.0, -1.0], [1.0, 1.0], DDPGConfig(gamma=cfg["gamma"], lr_actor=cfg["lr_actor"], lr_critic=cfg["lr_critic"], batch=cfg["batch"], buffer=cfg["buffer"], tau=cfg["tau"],
                                                             noise_sigma=cfg["noise_sigma"], warmup_steps=cfg["warmup"], hidden=tuple(cfg["critic_hidden"])), seed)

    def actor():
        inp = x = keras.Input((6,))
        for h in cfg["hidden"]:
            x = keras.layers.Dense(h, activation="relu", kernel_initializer="he_uniform")(x)
        return keras.Model(inp, keras.layers.Dense(2, activation=lambda v: keras.ops.clip(v, -1.0, 1.0), kernel_initializer="zeros")(x))

    agent.actor, agent.actor_t = actor(), actor()
    agent.actor_t.set_weights(agent.actor.get_weights())
    return agent


def actor_layers(agent) -> list:
    v = [np.asarray(a, dtype=float) for a in agent.actor.get_weights()]
    v[-2], v[-1] = v[-2] * LIMIT, v[-1] * LIMIT  # the policy works in fractions of V_max
    return [(v[k], v[k + 1]) for k in range(0, len(v), 2)]


class _Explorer:
    """Residual hook: the current actor plus Ornstein-Uhlenbeck noise per motor."""

    def __init__(self, agent, cfg, n, scale):
        self.agent, self.cfg, self.scale = agent, cfg, scale
        self.x, self.rng, self.last = np.zeros((n, 2)), np.random.default_rng([agent.seed, 23]), None

    def __call__(self, *feats):
        o = (np.stack(np.broadcast_arrays(*feats), -1) * self.scale).astype(np.float32)
        a = o
        w = self.agent.actor.get_weights() if self.agent.steps % 20 == 0 or not hasattr(self, "w") else self.w
        self.w = w
        for k in range(0, len(w), 2):
            a = a @ w[k] + w[k + 1]
            if k < len(w) - 2:
                a = np.maximum(a, 0.0)
        c = self.agent.cfg
        self.x += -c.noise_theta * self.x + c.noise_sigma * self.rng.standard_normal(self.x.shape)
        u = np.clip(np.clip(a, -1, 1) + self.x, -1, 1)
        self.last = o, u
        return u[:, 0] * LIMIT, u[:, 1] * LIMIT


def train(profile, params: FocParams, groups, cfg: dict, seed: int) -> dict:
    """``groups`` is a list of (conditions, refs, weight per condition). Reward: minus the weighted square
    of the true tracking error at the next instant, minus a small effort term."""
    agent, scale, t0 = make_agent(cfg, seed), default_in_scale(profile.si()), time.time()
    rng, hist, updates = np.random.default_rng([seed, 29]), [], 0
    while time.time() - t0 < cfg["minutes"] * 60:
        cond, refs, weight = groups[rng.integers(len(groups))]
        n, last = cond.n_env, np.round(cond.duration_s / PERIOD_S).astype(int)
        plant, ex = TwinPlant(), _Explorer(agent, cfg, n, scale)
        out, foc, prev, total, count = plant.reset(profile, cond), FocController(params, n, ex), None, 0.0, 0
        for k in range(int(last.max())):
            u = foc.step(out.measured, None, i_ref=(refs[0][k].astype(float), refs[1][k].astype(float)))
            o, a = ex.last
            if prev is not None:
                live = np.flatnonzero(k < last)
                for i in rng.choice(live, min(cfg["store"], len(live)), replace=False):
                    agent.buffer.add(prev[0][i], prev[1][i], prev[2][i], o[i], False)
                agent.steps += 1
                if agent.buffer.n >= cfg["warmup"]:
                    agent._train(*agent.buffer.sample(cfg["batch"]))
                    updates += 1
            out = plant.step(u)
            e2 = weight * ((foc.i_d_ref - out.true.i_d_a) ** 2 + (foc.i_q_ref - out.true.i_q_a) ** 2)
            r = -np.minimum(e2, 50.0) - cfg["effort"] * (a**2).sum(-1)
            prev = o, a, r
            total, count = total + float((e2 * (k < last)).sum()), count + int((k < last).sum())
            if k % 500 == 0 and time.time() - t0 > cfg["minutes"] * 60:
                break
        hist.append((updates, total / max(count, 1)))
    return {"weights": actor_layers(agent), "history": hist, "updates": updates, "seconds": time.time() - t0, "diverged": not all(np.isfinite(v).all() for layer in actor_layers(agent) for v in layer)}

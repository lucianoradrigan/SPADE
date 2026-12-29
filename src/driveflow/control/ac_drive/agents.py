"""DQN and PPO on a batch of simulated drives, in TensorFlow. Same seed and machine: same training.

DQN: replay, a target network that follows softly, Huber loss, epsilon falling during the first half of the training.
PPO: generalized advantage estimation, clipped ratio, one sigma per axis that does not depend on the state, and a value
network of its own. The end of an episode by time is not a failure: its value is bootstrapped. A trip is a failure.
"""

from __future__ import annotations

import numpy as np

from driveflow.control.ac_drive.env import DriveEnvBatch
from driveflow.control.ac_drive.objective import StageCost
from driveflow.control.ac_drive.policy import Policy, PolicyDefinition

#: drives simulated together
N_ENVS = {"dqn": 64, "ppo": 128}
#: control periods between two evaluations of the policy without exploration
EVALUATIONS = 20
#: scale of the reward inside the agents: it does not move the optimum, only the size of the network's outputs
REWARD_SCALE = 10.0


class Cancelled(Exception):
    """The callback asked to stop."""


def _network(sizes, activation, seed, last_scale=1.0):
    import tensorflow as tf

    rng, w = np.random.default_rng(seed), []
    for k, (a, b) in enumerate(zip(sizes, sizes[1:])):
        gain = last_scale if k == len(sizes) - 2 else (np.sqrt(2.0) if activation == "relu" else 1.0)
        w += [tf.Variable((gain * rng.standard_normal((a, b)) / np.sqrt(a)).astype(np.float32)), tf.Variable(np.zeros(b, np.float32))]
    return w


def _apply(w, x, activation):
    import tensorflow as tf

    f = tf.tanh if activation == "tanh" else tf.nn.relu
    for k in range(0, len(w) - 2, 2):
        x = f(x @ w[k] + w[k + 1])
    return x @ w[-2] + w[-1]


def evaluate(policy: Policy, cost: StageCost, seed: int = 90_001, n: int = 32, steps: int = 400) -> dict:
    """The policy without exploration on 32 drives that are always the same."""
    env = DriveEnvBatch(n, policy.kind, cost, seed=seed, steps=steps + 1)
    obs, total, trips, err = env.reset(), 0.0, 0, 0.0
    for _ in range(steps):
        obs, r, trip, _, _ = env.step(policy.act(obs))
        total, trips = total + float(r.mean()), trips + int(trip.sum())
        err += float(np.mean(np.abs(env.t_ref - env.sim.torque())))
    return {"mean_reward": total / steps, "trips": trips, "mean_torque_error_nm": err / steps}


def train(definition: PolicyDefinition, cost: StageCost, steps: int, seed: int, callback=None) -> tuple[Policy, dict]:
    """``steps``: control periods of experience, over all the drives. ``callback(done, history, policy)`` after every evaluation."""
    import tensorflow as tf

    tf.keras.utils.set_random_seed(int(seed))
    run = _dqn if definition.algorithm == "dqn" else _ppo
    history = {"steps": [], "eval_reward": [], "eval_torque_error_nm": [], "eval_trips": [], "train_reward": [], "loss": [], "exploration": []}

    def report(done, weights, train_reward, loss, exploration):
        policy = Policy({"definition": definition.to_dict(), "weights": [w.numpy().tolist() for w in weights]})
        e = evaluate(policy, cost)
        for k, v in (("steps", done), ("eval_reward", e["mean_reward"]), ("eval_torque_error_nm", e["mean_torque_error_nm"]), ("eval_trips", e["trips"]),
                     ("train_reward", train_reward), ("loss", loss), ("exploration", exploration)):
            history[k].append(v)
        if callback is not None and callback(done, history, policy):
            raise Cancelled
        return policy

    return run(definition, cost, int(steps), int(seed), report), history


def _dqn(p: PolicyDefinition, cost: StageCost, steps: int, seed: int, report) -> Policy:
    import tensorflow as tf

    n, batch, capacity = N_ENVS["dqn"], 512, 300_000
    env, rng = DriveEnvBatch(n, "finite", cost, seed=seed), np.random.default_rng(seed + 1)
    q, target = _network(p.sizes, p.activation, seed), _network(p.sizes, p.activation, seed)
    iterations = max(steps // n, EVALUATIONS)
    rate = tf.keras.optimizers.schedules.CosineDecay(1e-3, iterations, alpha=0.05)
    opt = tf.keras.optimizers.Adam(rate)
    O, O2 = np.zeros((capacity, env.obs_dim), np.float32), np.zeros((capacity, env.obs_dim), np.float32)
    A, R, D = np.zeros(capacity, np.int32), np.zeros(capacity, np.float32), np.zeros(capacity, np.float32)

    @tf.function(jit_compile=False)
    def learn(o, a, r, o2, d):
        best = tf.argmax(_apply(q, o2, p.activation), axis=1, output_type=tf.int32)               # double DQN
        y = r + p.gamma * (1 - d) * tf.gather(_apply(target, o2, p.activation), best, axis=1, batch_dims=1)
        with tf.GradientTape() as tape:
            e = tf.gather(_apply(q, o, p.activation), a, axis=1, batch_dims=1) - y
            loss = tf.reduce_mean(tf.where(tf.abs(e) < 1, 0.5 * e * e, tf.abs(e) - 0.5))
        opt.apply_gradients(zip(tape.gradient(loss, q), q))
        for a_, b_ in zip(q, target):
            b_.assign(0.99 * b_ + 0.01 * a_)
        return loss

    obs, at, full, losses, rewards, policy = env.reset(), 0, 0, [], [], None
    marks = set(np.linspace(0, iterations, EVALUATIONS + 1).astype(int)[1:].tolist())
    for k in range(1, iterations + 1):
        eps = p.eps_end + (p.eps_start - p.eps_end) * max(0.0, 1 - k / (0.5 * iterations))
        from driveflow.control.ac_drive.policy import forward

        a = np.argmax(forward([w.numpy() for w in q], obs, p.activation), axis=1)
        a = np.where(rng.uniform(size=n) < eps, rng.integers(8, size=n), a)
        nxt, r, trip, _, info = env.step(a)
        j = np.arange(at, at + n) % capacity
        O[j], A[j], R[j], O2[j], D[j] = obs, a, REWARD_SCALE * r, info["next"], trip
        obs, at, full = nxt, (at + n) % capacity, min(full + n, capacity)
        rewards.append(float(r.mean()))
        if full >= 4 * batch:
            s = rng.integers(full, size=batch)
            losses.append(learn(O[s], A[s], R[s], O2[s], D[s]))
        if k in marks:
            policy = report(k * n, q, float(np.mean(rewards)), float(np.mean([float(x) for x in losses])) if losses else None, eps)
            losses, rewards = [], []
    return policy


def _ppo(p: PolicyDefinition, cost: StageCost, steps: int, seed: int, report) -> Policy:
    import tensorflow as tf

    from driveflow.control.ac_drive.policy import forward

    n, length, epochs, batch, lam, clip = N_ENVS["ppo"], 64, 6, 1024, 0.95, 0.2
    env, rng = DriveEnvBatch(n, "continuous", cost, seed=seed), np.random.default_rng(seed + 1)
    mu, value = _network(p.sizes, p.activation, seed, last_scale=0.1), _network((env.obs_dim, 64, 64, 1), "tanh", seed + 7)
    log_sigma = tf.Variable(np.full(2, np.log(p.sigma_start), np.float32))
    updates = max(steps // (n * length), EVALUATIONS)
    rate = tf.keras.optimizers.schedules.CosineDecay(1e-3, updates * epochs * (n * length // batch), alpha=0.05)
    opt = tf.keras.optimizers.Adam(rate)
    variables = [*mu, *value, log_sigma]

    @tf.function(jit_compile=False)
    def learn(o, a, logp, adv, ret):
        with tf.GradientTape() as tape:
            z = (a - _apply(mu, o, p.activation)) * tf.exp(-log_sigma)
            new = -0.5 * tf.reduce_sum(z * z, axis=1) - tf.reduce_sum(log_sigma)
            ratio = tf.exp(new - logp)
            actor = -tf.reduce_mean(tf.minimum(ratio * adv, tf.clip_by_value(ratio, 1 - clip, 1 + clip) * adv))
            critic = tf.reduce_mean((ret - _apply(value, o, "tanh")[:, 0]) ** 2)
            loss = actor + 0.5 * critic
        g, _ = tf.clip_by_global_norm(tape.gradient(loss, variables), 0.5)
        opt.apply_gradients(zip(g, variables))
        return loss

    obs, policy = env.reset(), None
    marks = set(np.linspace(0, updates, EVALUATIONS + 1).astype(int)[1:].tolist())
    for u in range(1, updates + 1):
        W, V, ls = [w.numpy() for w in mu], [w.numpy() for w in value], log_sigma.numpy()
        o_, a_, l_, r_, v_, nv_, trip_, over_ = ([] for _ in range(8))
        for _ in range(length):
            m = forward(W, obs, p.activation)
            noise = rng.standard_normal(m.shape).astype(np.float32)
            a = m + np.exp(ls) * noise
            nxt, r, trip, over, info = env.step(env.d.v_max * a)
            o_.append(obs), a_.append(a), l_.append(-0.5 * (noise**2).sum(axis=1) - ls.sum()), r_.append(REWARD_SCALE * r)
            v_.append(forward(V, obs, "tanh")[:, 0]), nv_.append(forward(V, info["next"], "tanh")[:, 0]), trip_.append(trip), over_.append(over)
            obs = nxt
        r_, v_, nv_, trip_, over_ = (np.asarray(x, np.float32) for x in (r_, v_, nv_, trip_, over_))
        delta, adv, run = r_ + p.gamma * (1 - trip_) * nv_ - v_, np.zeros_like(r_), np.zeros(n, np.float32)
        for k in range(length - 1, -1, -1):
            run = delta[k] + p.gamma * lam * (1 - over_[k]) * run
            adv[k] = run
        ret = (adv + v_).ravel()
        adv = adv.ravel()
        adv = (adv - adv.mean()) / (adv.std() + 1e-8)
        o, a, lp, losses = np.concatenate(o_), np.concatenate(a_), np.concatenate(l_).astype(np.float32), []
        for _ in range(epochs):
            order = rng.permutation(len(o))
            for s in np.split(order, len(o) // batch):
                losses.append(learn(o[s], a[s], lp[s], adv[s], ret[s]))
        if u in marks:
            policy = report(u * n * length, mu, float(r_.mean()) / REWARD_SCALE, float(np.mean([float(x) for x in losses])), float(np.exp(ls).mean()))
    return policy

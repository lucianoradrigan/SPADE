"""What an agent learns, written down: the definition the user chooses and the trained policy as a controller.

- DQN: pi(s) = argmax_a Q(s, a) over the eight switching states; while it learns, a random state with probability epsilon.
- PPO: pi(a|s) = N(mu(s), sigma²) over the dq voltage; the trained controller applies mu(s), limited to the inverter's circle.

``Q`` and ``mu`` are the network of the definition. Without hidden layers the policy is linear, mu(s) = K·s + b, and its
gains can be read.
"""

from __future__ import annotations

import dataclasses

import numpy as np

from driveflow.control.ac_drive.env import OBS
from driveflow.control.ac_drive.plant import Drive, load_drive

ALGORITHMS = {"dqn": "finite", "ppo": "continuous"}
ACTIVATIONS = ("tanh", "relu")
#: name -> (label, hidden layers): the menu of the page; "custom" is written by the user
NETWORKS = {"linear": ("Linear, no hidden layer", ()), "small": ("Small, 32 × 32", (32, 32)), "medium": ("Medium, 64 × 64", (64, 64)), "large": ("Large, 128 × 128", (128, 128))}


@dataclasses.dataclass(frozen=True)
class PolicyDefinition:
    """The policy of an agent and how it explores. ``sigma_start`` is of PPO (share of V_max), the ``eps`` values of DQN."""

    algorithm: str
    hidden: tuple = (64, 64)
    activation: str = "tanh"
    gamma: float = 0.9
    eps_start: float = 1.0
    eps_end: float = 0.05
    sigma_start: float = 0.3

    def __post_init__(self):
        object.__setattr__(self, "hidden", tuple(int(h) for h in self.hidden))
        if self.algorithm not in ALGORITHMS:
            raise ValueError(f"algorithm must be one of {tuple(ALGORITHMS)}, got {self.algorithm!r}")
        if self.activation not in ACTIVATIONS:
            raise ValueError(f"activation must be one of {ACTIVATIONS}, got {self.activation!r}")
        if len(self.hidden) > 3 or any(not 1 <= h <= 256 for h in self.hidden):
            raise ValueError(f"at most 3 hidden layers of 1 to 256 units, got {self.hidden}")
        if not 0 <= self.gamma < 1:
            raise ValueError(f"gamma must be in [0, 1), got {self.gamma}")
        if not 0 <= self.eps_end <= self.eps_start <= 1:
            raise ValueError("epsilon must satisfy 0 <= end <= start <= 1")
        if not 0 < self.sigma_start <= 1:
            raise ValueError(f"sigma must be in (0, 1], got {self.sigma_start}")

    @property
    def kind(self) -> str:
        return ALGORITHMS[self.algorithm]

    @property
    def sizes(self) -> tuple:
        return (len(OBS[self.kind]), *self.hidden, 8 if self.algorithm == "dqn" else 2)

    @property
    def parameters(self) -> int:
        return sum((a + 1) * b for a, b in zip(self.sizes, self.sizes[1:]))

    def to_dict(self) -> dict:
        return {**dataclasses.asdict(self), "hidden": list(self.hidden)}

    def latex(self) -> str:
        net = "Q_\\theta(s,a)" if self.algorithm == "dqn" else "\\mu_\\theta(s)"
        body = "K\\,s + b" if not self.hidden else f"W_{{{len(self.hidden) + 1}}}\\,h_{{{len(self.hidden)}}} + b,\\quad h_j = \\{self.activation if self.activation == 'tanh' else 'mathrm{ReLU}'}(W_j h_{{j-1}} + b_j),\\; h_0 = s"
        rule = r"\pi(s) = \arg\max_{a\in\{0,\dots,7\}} Q_\theta(s,a)" if self.algorithm == "dqn" else r"\pi_\theta(a\mid s) = \mathcal{N}\!\left(\mu_\theta(s),\,\sigma^2\right),\qquad u_{dq} = V_{max}\,a"
        return rule + r",\qquad " + net + " = " + body


def forward(weights, x, activation: str) -> np.ndarray:
    for k in range(0, len(weights) - 2, 2):
        x = x @ weights[k] + weights[k + 1]
        x = np.tanh(x) if activation == "tanh" else np.maximum(x, 0.0)
    return x @ weights[-2] + weights[-1]


class Policy:
    """A trained policy without TensorFlow: ``act(observation)``."""

    def __init__(self, data: dict, drive: Drive | None = None):
        self.data, self.definition = data, PolicyDefinition(**data["definition"])
        self.kind, self.weights = self.definition.kind, [np.asarray(w, dtype=np.float32) for w in data["weights"]]
        self.v_max = (drive or load_drive()).v_max

    def output(self, obs) -> np.ndarray:
        """Q of the eight states, or the dq voltage as a share of V_max."""
        return forward(self.weights, np.asarray(obs, dtype=np.float32), self.definition.activation)

    def act(self, obs):
        y = self.output(obs)
        return np.argmax(y, axis=-1) if self.kind == "finite" else self.v_max * y.astype(np.float64)

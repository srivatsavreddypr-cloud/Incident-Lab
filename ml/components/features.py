import numpy as np
from incidentlab.simulator import SERVICES, METRICS

SCALE = np.array([15, 0.015, 15, 15, 20])
FEATURE_NAMES = [f"delta_{m}" for m in METRICS] + [
    "child_latency_delta",
    "parent_latency_delta",
    "recent_deploy",
    "latency_slope",
]


def matrix(obs):
    return np.array(
        [
            [[step["services"][s][m] for m in METRICS] for s in SERVICES]
            for step in obs["telemetry"]
        ]
    )


def features(obs):
    a = matrix(obs)
    base = np.median(a[:8], axis=0)
    recent = np.mean(a[-6:], axis=0)
    delta = (recent - base) / SCALE
    rows = []
    for i, s in enumerate(SERVICES):
        children = [SERVICES.index(c) for c in obs["dependencies"][s]]
        parents = [
            SERVICES.index(p) for p, cs in obs["dependencies"].items() if s in cs
        ]
        rows.append(
            list(delta[i])
            + [
                max(delta[children, 0], default=0),
                max(delta[parents, 0], default=0),
                float(any(d["service"] == s for d in obs["deployments"])),
                float((a[-6:, i, 0].mean() - a[-12:-6, i, 0].mean()) / 15),
            ]
        )
    return np.asarray(rows)


def anomaly_windows(obs):
    a = matrix(obs)
    base = np.median(a[:8], axis=0)
    return ((a[8:] - base) / SCALE).reshape(-1, 5)

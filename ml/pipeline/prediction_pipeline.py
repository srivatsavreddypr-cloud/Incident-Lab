import numpy as np
from sklearn.ensemble import IsolationForest, HistGradientBoostingClassifier
from incidentlab.simulator import SERVICES, FAULTS, simulate
from ml.components.features import features, anomaly_windows, FEATURE_NAMES


class Models:
    def __init__(self, seed=71, count=420):
        self.seed = seed
        rng = np.random.default_rng(seed)
        healthy = []
        for i in range(100):
            e = simulate(
                seed * 10000 + i,
                "healthy" if i % 2 else "healthy_spike",
                severity=float(rng.uniform(0.5, 1.6)),
            )
            healthy.append(anomaly_windows(e.observation))
        self.detector = IsolationForest(
            n_estimators=100, contamination=0.025, random_state=seed, n_jobs=1
        )
        self.detector.fit(np.concatenate(healthy))
        X, y = [], []
        train_faults = [f for f in FAULTS if FAULTS[f]["roots"]]
        for i in range(count):
            e = simulate(
                seed * 10000 + 1000 + i,
                train_faults[i % len(train_faults)],
                severity=float(rng.uniform(0.45, 1.6)),
            )
            X.extend(features(e.observation))
            y.extend([int(s == e.truth["root"]) for s in SERVICES])
        self.ranker = HistGradientBoostingClassifier(
            max_iter=90, max_leaf_nodes=12, l2_regularization=2, random_state=seed
        )
        self.ranker.fit(np.array(X), np.array(y))
        no_graph = np.array(X)
        no_graph[:, 5:7] = 0
        self.no_graph_ranker = HistGradientBoostingClassifier(
            max_iter=90, max_leaf_nodes=12, l2_regularization=2, random_state=seed
        )
        self.no_graph_ranker.fit(no_graph, np.array(y))
        self.training = {
            "seed": seed,
            "training_incidents": count,
            "healthy_training_episodes": 100,
            "features": FEATURE_NAMES,
            "ranker": "HistGradientBoostingClassifier",
            "detector": "IsolationForest",
            "probabilities": "uncalibrated ranking scores, not confidence",
        }

    @classmethod
    def from_artifact(cls, path):
        from ml.utils.main_utils.utils import load_object

        bundle = load_object(path)
        if bundle.get("format_version") != 1:
            raise ValueError("Unsupported model artifact version")
        instance = cls.__new__(cls)
        for key in ("ranker", "no_graph_ranker", "detector", "training"):
            setattr(instance, key, bundle[key])
        instance.seed = instance.training["seed"]
        return instance

    def investigate(self, obs, use_graph=True):
        X = features(obs)
        if not use_graph:
            X = X.copy()
            X[:, 5:7] = 0
        scores = (self.ranker if use_graph else self.no_graph_ranker).predict_proba(X)[
            :, 1
        ]
        ranking = sorted(
            [
                {
                    "service": s,
                    "score": round(float(scores[i]), 4),
                    "features": {
                        k: round(float(v), 3) for k, v in zip(FEATURE_NAMES, X[i])
                    },
                }
                for i, s in enumerate(SERVICES)
            ],
            key=lambda x: x["score"],
            reverse=True,
        )
        a = anomaly_windows(obs)
        values = -self.detector.decision_function(a).reshape(-1, len(SERVICES))
        # Require a sustained anomaly in one service to reduce single-window noise.
        flags = values > 0
        first = None
        for t in range(2, len(flags)):
            if np.any(flags[t - 2 : t + 1].all(axis=0)):
                first = t + 8
                break
        active = bool(np.any(flags[-3:].all(axis=0)))
        gap = ranking[0]["score"] - ranking[1]["score"]
        return {
            "detected": active,
            "first_detection_window": first,
            "ranking": ranking,
            "abstain": bool(not active or ranking[0]["score"] < 0.45 or gap < 0.12),
            "score_gap": round(gap, 4),
            "anomaly_scores": [round(float(v), 4) for v in values.max(axis=1)],
        }


def rules_baseline(obs):
    X = features(obs)
    score = np.maximum(X[:, :5], 0).sum(axis=1)
    # Baseline deliberately simple and specified, not fitted on benchmark incidents.
    detected = bool(np.any(X[:, 0] > 3) or np.any(X[:, 1] > 3))
    return {"detected": detected, "ranking": [SERVICES[i] for i in np.argsort(-score)]}


PredictionPipeline = Models

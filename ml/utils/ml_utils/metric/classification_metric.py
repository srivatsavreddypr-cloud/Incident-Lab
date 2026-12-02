import time
import numpy as np
from sklearn.metrics import (
    f1_score,
    precision_score,
    recall_score,
    average_precision_score,
)


def ranking_metrics(model, data):
    started = time.perf_counter()
    scores = model.predict_proba(data["X"])[:, 1]
    elapsed = (time.perf_counter() - started) * 1000
    pred = scores >= 0.5
    top1 = []
    top3 = []
    for group in np.unique(data["groups"]):
        mask = data["groups"] == group
        labels = data["y"][mask]
        order = np.argsort(-scores[mask], kind="stable")
        top1.append(labels[order[0]] == 1)
        top3.append(np.any(labels[order[:3]] == 1))
    return {
        "root_top1_accuracy": float(np.mean(top1)),
        "root_top3_accuracy": float(np.mean(top3)),
        "candidate_f1": float(f1_score(data["y"], pred, zero_division=0)),
        "candidate_precision": float(precision_score(data["y"], pred, zero_division=0)),
        "candidate_recall": float(recall_score(data["y"], pred, zero_division=0)),
        "candidate_average_precision": float(
            average_precision_score(data["y"], scores)
        ),
        "batch_prediction_ms": elapsed,
        "fault_episodes": len(top1),
    }


def detector_metrics(model, data):
    predictions = []
    started = time.perf_counter()
    for windows in data["episode_windows"]:
        flags = model.decision_function(windows).reshape(-1, 5) < 0
        predictions.append(bool(np.any(flags[-3:].all(axis=0))))
    pred = np.array(predictions)
    truth = data["episode_active"]
    recall = float(pred[truth].mean())
    false_rate = float(pred[~truth].mean())
    return {
        "detection_recall": recall,
        "false_alert_episode_rate": false_rate,
        "balanced_accuracy": (recall + 1 - false_rate) / 2,
        "batch_prediction_ms": (time.perf_counter() - started) * 1000,
        "fault_episodes": int(truth.sum()),
        "healthy_episodes": int((~truth).sum()),
    }

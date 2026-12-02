import csv
import platform
import time
import warnings
import numpy as np
from sklearn.base import clone
from ml.entity.artifact_entity import ModelTrainerArtifact
from ml.utils.ml_utils.model.estimator import make_classifier, make_detector
from ml.utils.ml_utils.metric.classification_metric import (
    ranking_metrics,
    detector_metrics,
)
from ml.utils.main_utils.utils import save_json, save_object
from ml.components.features import FEATURE_NAMES


class ModelTrainer:
    def __init__(self, data_transformation_artifact, model_trainer_config):
        self.data_transformation_artifact = data_transformation_artifact
        self.model_trainer_config = model_trainer_config
        self.artifact = data_transformation_artifact
        self.config = model_trainer_config

    def load_transformed_data(self):
        """Load train, validation and test arrays produced by transformation."""
        data = {}
        for split, path in self.artifact.transformed_paths.items():
            with np.load(path, allow_pickle=False) as arrays:
                data[split] = {key: arrays[key] for key in arrays.files}
        return data

    def initiate_model_trainer(self):
        return self.train_model(self.load_transformed_data())

    def train_model(self, data):
        """Fit candidates on train, select on validation, evaluate once on test."""
        cfg = self.config.training_pipeline_config
        # Build every requested estimator first; missing optional libraries are an explicit failure, not silent skipping.
        classifiers = {
            name: make_classifier(name, cfg.seed) for name in cfg.classifiers
        }
        detectors = {name: make_detector(name, cfg.seed) for name in cfg.detectors}
        out = self.config.output_dir
        reports = {"classifiers": {}, "detectors": {}}
        for family, models in [("classifiers", classifiers), ("detectors", detectors)]:
            for name, model in models.items():
                print(f"Training {family}: {name}", flush=True)
                start = time.perf_counter()
                with warnings.catch_warnings(record=True) as caught:
                    warnings.simplefilter("always")
                    if family == "classifiers":
                        model.fit(data["train"]["X"], data["train"]["y"])
                    else:
                        # Fixed train-only subsample bounds expensive density/SVM fitting; equal data for all detectors.
                        healthy = data["train"]["healthy_windows"]
                        rng = np.random.default_rng(cfg.seed)
                        rows = rng.choice(
                            len(healthy), min(len(healthy), 4000), replace=False
                        )
                        model.fit(healthy[rows])
                metrics = (
                    ranking_metrics if family == "classifiers" else detector_metrics
                )
                reports[family][name] = {
                    "fit_seconds": time.perf_counter() - start,
                    "warnings": list(dict.fromkeys(str(w.message) for w in caught)),
                    "train": metrics(model, data["train"]),
                    "validation": metrics(model, data["validation"]),
                }
                save_object(out / "models" / f"{name}.joblib", model)
        # Validation alone selects the winner. Test results are computed only after this decision.
        classifier = max(
            cfg.classifiers,
            key=lambda n: (
                reports["classifiers"][n]["validation"]["root_top1_accuracy"],
                reports["classifiers"][n]["validation"]["candidate_average_precision"],
            ),
        )
        detector = max(
            cfg.detectors,
            key=lambda n: (
                reports["detectors"][n]["validation"]["balanced_accuracy"],
                -reports["detectors"][n]["validation"]["false_alert_episode_rate"],
            ),
        )
        for family, models in [("classifiers", classifiers), ("detectors", detectors)]:
            metrics = ranking_metrics if family == "classifiers" else detector_metrics
            for name, model in models.items():
                reports[family][name]["test"] = metrics(model, data["test"])
        no_graph = clone(classifiers[classifier])
        X = data["train"]["X"].copy()
        X[:, 5:7] = 0
        no_graph.fit(X, data["train"]["y"])
        masked = {**data["test"], "X": data["test"]["X"].copy()}
        masked["X"][:, 5:7] = 0
        training = {
            "seed": cfg.seed,
            "training_incidents": len(data["train"]["episode_ids"]),
            "features": FEATURE_NAMES,
            "ranker": classifier,
            "detector": detector,
            "probabilities": "uncalibrated ranking scores, not confidence",
            "run_id": cfg.run_id,
            "selection": "validation only; fixed hyperparameters, no test tuning",
        }
        bundle = {
            "format_version": 1,
            "ranker": classifiers[classifier],
            "no_graph_ranker": no_graph,
            "detector": detectors[detector],
            "training": training,
        }
        report = {
            "dataset": cfg.data_source,
            "hardware": platform.machine(),
            "training": training,
            "selection": {"classifier": classifier, "detector": detector},
            "models": reports,
            "no_graph_ablation_test": ranking_metrics(no_graph, masked),
            "limitations": [
                "Whole-incident splits; fixed topology. Source provenance is in the ingestion manifest.",
                "All hyperparameters fixed before evaluation; no hyperparameter-search claim.",
                "Anomaly detection uses final three windows; no production alert-rate claim.",
                "Test metrics do not select deployed models. Model scores are not calibrated.",
                "Different model families have different inductive biases; no real-world superiority established.",
            ],
        }
        model_path = out / "model.joblib"
        report_path = out / "comparison.json"
        save_object(model_path, bundle)
        save_json(report_path, report)
        with (out / "leaderboard.csv").open("w", newline="") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=[
                    "family",
                    "model",
                    "selected",
                    "validation_score",
                    "test_score",
                    "fit_seconds",
                ],
            )
            writer.writeheader()
            for family in reports:
                metric = (
                    "root_top1_accuracy"
                    if family == "classifiers"
                    else "balanced_accuracy"
                )
                for name, result in reports[family].items():
                    writer.writerow(
                        {
                            "family": family,
                            "model": name,
                            "selected": name in {classifier, detector},
                            "validation_score": result["validation"][metric],
                            "test_score": result["test"][metric],
                            "fit_seconds": result["fit_seconds"],
                        }
                    )
        # The live bundle is replaced atomically only after all requested models and evaluation finish.
        save_object(cfg.model_path, bundle)
        save_json(
            cfg.model_path.parent.parent / "reports" / "model_comparison.json", report
        )
        return ModelTrainerArtifact(model_path, report_path, classifier, detector)

import numpy as np
from incidentlab.simulator import SERVICES, METRICS, DEPENDENCIES
from ml.components.features import matrix
from ml.entity.artifact_entity import DataValidationArtifact
from ml.utils.main_utils.utils import read_json, save_json


class DataValidation:
    def __init__(self, data_ingestion_artifact, data_validation_config):
        self.data_ingestion_artifact = data_ingestion_artifact
        self.data_validation_config = data_validation_config
        self.artifact = data_ingestion_artifact
        self.config = data_validation_config

    @staticmethod
    def read_data(file_path):
        """Incidents contain nested telemetry; preserve JSON rather than flattening prematurely."""
        return read_json(file_path)

    def detect_dataset_drift(self):
        """Descriptive train-vs-validation KS checks; never select models using test drift."""
        from scipy.stats import ks_2samp
        from ml.components.features import FEATURE_NAMES, features

        arrays = {}
        for split in ("train", "validation"):
            # One vector per incident avoids pretending correlated service rows are independent.
            arrays[split] = np.array(
                [
                    features(row["observation"]).mean(axis=0)
                    for row in self.read_data(self.artifact.split_paths[split])
                ]
            )
        report = {}
        for index, name in enumerate(FEATURE_NAMES):
            result = ks_2samp(arrays["train"][:, index], arrays["validation"][:, index])
            report[name] = {
                "statistic": float(result.statistic),
                "p_value": float(result.pvalue),
                "drift_flag": bool(result.pvalue < 0.05),
            }
        path = self.config.output_dir / "drift_report.json"
        save_json(
            path,
            {
                "comparison": "train versus validation",
                "features": report,
                "note": "Exploratory uncorrected KS flags, not a production drift guarantee or a training gate.",
            },
        )
        return path

    def initiate_data_validation(self):
        errors = []
        seen = set()
        summary = {}
        for split, path in self.artifact.split_paths.items():
            rows = self.read_data(path)
            active = 0
            if not rows:
                errors.append(f"{split}: empty split")
            for row in rows:
                try:
                    eid = row["episode_id"]
                    if eid in seen:
                        raise ValueError("duplicate episode across or within splits")
                    seen.add(eid)
                    obs = row["observation"]
                    truth = row["truth"]
                    if (
                        obs["services"] != SERVICES
                        or obs["dependencies"] != DEPENDENCIES
                    ):
                        raise ValueError("unsupported service topology")
                    if {"root", "truth", "fault"} & set(obs):
                        raise ValueError("target leakage into observation")
                    a = matrix(obs)
                    if a.shape != (36, 5, 5) or not np.isfinite(a).all():
                        raise ValueError("invalid telemetry shape or numeric values")
                    if np.any(a[:, :, 0] <= 0) or np.any(
                        (a[:, :, 1] < 0) | (a[:, :, 1] > 1)
                    ):
                        raise ValueError("invalid latency or error rate")
                    if np.any((a[:, :, 2:] < 0) | (a[:, :, 2:] > 100)):
                        raise ValueError("invalid utilization")
                    if truth["active"] and truth["root"] not in SERVICES:
                        raise ValueError("invalid root label")
                    if not truth["active"] and truth["root"] is not None:
                        raise ValueError("healthy episode has root label")
                    if truth["active"] and truth["onset"] < 8:
                        raise ValueError("fault inside assumed healthy baseline")
                    active += int(truth["active"])
                except (KeyError, ValueError, TypeError) as exc:
                    errors.append(f"{split}: {exc}")
            if not 0 < active < len(rows):
                errors.append(f"{split}: requires healthy and faulty episodes")
            summary[split] = {
                "episodes": len(rows),
                "faulty": active,
                "healthy": len(rows) - active,
            }
        report = self.config.output_dir / "report.json"
        save_json(
            report,
            {
                "valid": not errors,
                "errors": errors,
                "splits": summary,
                "split_unit": "whole incident",
                "drift_note": "See descriptive train-versus-validation drift_report.json; no production drift claim.",
            },
        )
        if errors:
            raise ValueError("; ".join(errors[:5]))
        self.detect_dataset_drift()
        return DataValidationArtifact(self.artifact.split_paths, report, True)

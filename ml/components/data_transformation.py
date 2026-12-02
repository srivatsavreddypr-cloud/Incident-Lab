import numpy as np
from sklearn.preprocessing import StandardScaler
from ml.components.features import features, anomaly_windows, FEATURE_NAMES, SCALE
from ml.entity.artifact_entity import DataTransformationArtifact
from ml.utils.main_utils.utils import read_json, save_json, save_object
from incidentlab.simulator import SERVICES


class DataTransformation:
    def __init__(self, data_validation_artifact, data_transformation_config):
        self.data_validation_artifact = data_validation_artifact
        self.data_transformation_config = data_transformation_config
        self.artifact = data_validation_artifact
        self.config = data_transformation_config

    def initiate_data_transformation(self):
        if not self.artifact.validation_status:
            raise ValueError("Input has not passed validation")
        paths = {}
        for split, path in self.artifact.split_paths.items():
            paths[split] = self.transform_split(split, path)
        # Inspectable train-only preprocessor. Each candidate pipeline fits its own scaler on train only.
        with np.load(paths["train"]) as data:
            scaler = self.get_data_transformer_object().fit(data["X"])
        prep = self.config.output_dir / "preprocessor.joblib"
        save_object(prep, scaler)
        save_json(
            self.config.output_dir / "feature_schema.json",
            {
                "features": FEATURE_NAMES,
                "delta_scale": SCALE.tolist(),
                "fit_scope": "training split only",
                "inference": "Use full model bundle; do not apply this inspection scaler twice.",
            },
        )
        return DataTransformationArtifact(paths, prep)

    @staticmethod
    def get_data_transformer_object():
        """Train-only inspection scaler; fitted candidate pipelines own inference scaling."""
        return StandardScaler()

    def transform_split(self, split, path):
        """Convert each incident into root-cause candidates and anomaly windows."""
        rows = read_json(path)
        X = []
        y = []
        groups = []
        healthy = []
        episodes = []
        for row in rows:
            windows = anomaly_windows(row["observation"])
            episodes.append(
                {
                    "id": row["episode_id"],
                    "active": row["truth"]["active"],
                    "windows": windows,
                }
            )
            if row["truth"]["active"]:
                X.extend(features(row["observation"]))
                y.extend([int(s == row["truth"]["root"]) for s in SERVICES])
                groups.extend([row["episode_id"]] * len(SERVICES))
            else:
                healthy.append(windows)
        out = self.config.output_dir / f"{split}.npz"
        out.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            out,
            X=np.asarray(X),
            y=np.asarray(y),
            groups=np.asarray(groups),
            healthy_windows=np.concatenate(healthy),
            episode_windows=np.stack([e["windows"] for e in episodes]),
            episode_active=np.array([e["active"] for e in episodes]),
            episode_ids=np.array([e["id"] for e in episodes]),
        )
        return out

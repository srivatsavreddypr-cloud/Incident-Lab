"""Source -> feature store -> whole-incident train/validation/test split."""

import hashlib
import logging
from sklearn.model_selection import train_test_split
from ml.data_access.incident_data import IncidentData
from ml.entity.artifact_entity import DataIngestionArtifact
from ml.utils.main_utils.utils import save_json


class DataIngestion:
    def __init__(self, data_ingestion_config):
        self.data_ingestion_config = data_ingestion_config
        self.config = data_ingestion_config  # Backward-compatible attribute.
        self.logger = logging.getLogger(
            "incidentlab.training." + self.config.training_pipeline_config.run_id
        )

    def export_source_as_records(self):
        """The source is explicitly configured: locally generated simulator data or a saved JSON file."""
        cfg = self.config.training_pipeline_config
        self.logger.info("Reading data source: %s", cfg.data_source)
        records = IncidentData(cfg).read_records()
        ids = [row.get("episode_id") for row in records]
        if any(not isinstance(eid, str) or not eid for eid in ids):
            raise ValueError("Every incident needs a nonempty string episode_id")
        if len(ids) != len(set(ids)):
            raise ValueError(
                "Duplicate episode IDs in source; refuse leakage across splits"
            )
        # Reject duplicate observations even if a source assigns them different IDs.
        import json

        fingerprints = [
            hashlib.sha256(
                json.dumps(row["observation"], sort_keys=True).encode()
            ).hexdigest()
            for row in records
        ]
        if len(fingerprints) != len(set(fingerprints)):
            raise ValueError("Duplicate incident observations in source")
        return records

    def export_data_into_feature_store(self, records):
        """Persist the exact input snapshot before splitting; nested data stays JSON."""
        save_json(self.config.feature_store_file_path, records)
        return records

    @staticmethod
    def get_stratification_labels(records):
        # Healthy and each root service should occur in every split.
        return [
            row["truth"]["root"] if row["truth"]["active"] else "healthy"
            for row in records
        ]

    def split_data_as_train_test(self, records):
        """Split whole episodes, then reserve validation from the remaining train set.

        Never split rows of service/window features: that would leak the same
        incident into training and testing. Test is held out from model selection.
        """
        cfg = self.config.training_pipeline_config
        total = cfg.train_episodes + cfg.validation_episodes + cfg.test_episodes
        # For simulator inputs these are exact requested counts. For external
        # inputs the same proportions apply to all source records.
        test_count = max(1, round(len(records) * cfg.test_episodes / total))
        validation_count = max(1, round(len(records) * cfg.validation_episodes / total))
        remaining, test = train_test_split(
            records,
            test_size=test_count,
            random_state=cfg.seed,
            stratify=self.get_stratification_labels(records),
        )
        train, validation = train_test_split(
            remaining,
            test_size=validation_count,
            random_state=cfg.seed + 1,
            stratify=self.get_stratification_labels(remaining),
        )
        splits = {"train": train, "validation": validation, "test": test}
        paths = {
            "train": self.config.training_file_path,
            "validation": self.config.validation_file_path,
            "test": self.config.testing_file_path,
        }
        for split, rows in splits.items():
            save_json(paths[split], rows)
            self.logger.info("Saved %s: %d whole incidents", split, len(rows))
        return paths

    def initiate_data_ingestion(self):
        # 1. Generate synthetic incidents or read the selected local JSON file.
        records = self.export_source_as_records()
        # 2. Save exactly what was read so the dataset can be inspected.
        self.export_data_into_feature_store(records)
        # 3. Keep complete incidents together when splitting the dataset.
        paths = self.split_data_as_train_test(records)
        cfg = self.config.training_pipeline_config
        manifest = {
            "source": cfg.data_source,
            "seed": cfg.seed,
            "source_path": str(cfg.source_path) if cfg.data_source == "json" else None,
            "feature_store": str(self.config.feature_store_file_path),
            "source_records": len(records),
            "split_unit": "whole incident",
            "split_method": "stratified train_test_split; separate validation",
            "source_sha256": hashlib.sha256(
                self.config.feature_store_file_path.read_bytes()
            ).hexdigest(),
            "splits": {},
        }
        from ml.utils.main_utils.utils import read_json

        for split, path in paths.items():
            manifest["splits"][split] = {
                "episodes": len(read_json(path)),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        path = self.config.output_dir / "manifest.json"
        save_json(path, manifest)
        return DataIngestionArtifact(paths, path, self.config.feature_store_file_path)

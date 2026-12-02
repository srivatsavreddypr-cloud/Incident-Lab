import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from ml.components.data_ingestion import DataIngestion
from ml.data_access.incident_data import IncidentData
from ml.entity.config_entity import TrainingPipelineConfig, DataIngestionConfig
from ml.utils.main_utils.utils import read_json


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.cfg = TrainingPipelineConfig(
            artifact_root=self.root / "runs",
            train_episodes=35,
            validation_episodes=35,
            test_episodes=35,
        )
        self.rows = IncidentData(self.cfg).generate_simulator_records()

    def test_json_source_manifest_and_reproducible_whole_incident_split(self):
        source = self.root / "input.json"
        source.write_text(json.dumps(self.rows))
        self.cfg.data_source = "json"
        self.cfg.source_path = source
        stage = DataIngestion(DataIngestionConfig(self.cfg))
        first = stage.initiate_data_ingestion()
        split1 = {k: read_json(p) for k, p in first.split_paths.items()}
        second = stage.initiate_data_ingestion()
        self.assertEqual(
            split1, {k: read_json(p) for k, p in second.split_paths.items()}
        )
        self.assertEqual(read_json(first.feature_store_file_path), self.rows)
        self.assertEqual(read_json(first.manifest_path)["source"], "json")
        self.assertEqual([len(v) for v in split1.values()], [35, 35, 35])
        ids = [r["episode_id"] for v in split1.values() for r in v]
        self.assertEqual(len(ids), len(set(ids)))

    def test_duplicate_observation_rejected_even_with_different_id(self):
        rows = self.rows + [dict(self.rows[0], episode_id="new-id")]
        with patch.object(IncidentData, "read_records", return_value=rows):
            with self.assertRaisesRegex(ValueError, "Duplicate incident"):
                DataIngestion(DataIngestionConfig(self.cfg)).initiate_data_ingestion()

    def test_unsupported_data_source_rejected(self):
        with self.assertRaisesRegex(ValueError, "simulator or json"):
            TrainingPipelineConfig(data_source="unsupported")

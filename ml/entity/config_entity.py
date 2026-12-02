from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from ml.constant.training_pipeline import ROOT, SEED, CLASSIFIERS, DETECTORS


@dataclass
class TrainingPipelineConfig:
    artifact_root: Path = ROOT / "artifacts"
    model_path: Path = ROOT / "final_model" / "model.joblib"
    data_source: str = "simulator"
    source_path: Path | None = None
    seed: int = SEED
    train_episodes: int = 350
    validation_episodes: int = 105
    test_episodes: int = 140
    classifiers: tuple = CLASSIFIERS
    detectors: tuple = DETECTORS
    run_id: str = field(
        default_factory=lambda: datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        + "_"
        + uuid4().hex[:8]
    )

    def __post_init__(self):
        if self.data_source not in {"simulator", "json"}:
            raise ValueError("data_source must be simulator or json")
        if self.data_source == "json" and not self.source_path:
            raise ValueError("JSON ingestion requires source_path")
        if self.source_path is not None:
            self.source_path = Path(self.source_path)
        self.artifact_root = Path(self.artifact_root)
        self.model_path = Path(self.model_path)
        if min(self.train_episodes, self.validation_episodes, self.test_episodes) < 35:
            raise ValueError("Each split needs at least 35 episodes")
        if self.seed < 0:
            raise ValueError("seed must be nonnegative")
        if not self.classifiers or set(self.classifiers) - set(CLASSIFIERS):
            raise ValueError("Unknown or empty classifier selection")
        if not self.detectors or set(self.detectors) - set(DETECTORS):
            raise ValueError("Unknown or empty detector selection")
        if len(set(self.classifiers)) != len(self.classifiers) or len(
            set(self.detectors)
        ) != len(self.detectors):
            raise ValueError("Duplicate models")

    @property
    def artifact_dir(self):
        return self.artifact_root / self.run_id


@dataclass
class StageConfig:
    training_pipeline_config: TrainingPipelineConfig
    stage: str

    @property
    def output_dir(self):
        return self.training_pipeline_config.artifact_dir / self.stage


class DataIngestionConfig(StageConfig):
    def __init__(self, c):
        super().__init__(c, "data_ingestion")
        self.feature_store_file_path = (
            self.output_dir / "feature_store" / "incidents.json"
        )
        self.training_file_path = self.output_dir / "ingested" / "train.json"
        self.validation_file_path = self.output_dir / "ingested" / "validation.json"
        self.testing_file_path = self.output_dir / "ingested" / "test.json"
        self.train_test_split_ratio = c.test_episodes / (
            c.train_episodes + c.validation_episodes + c.test_episodes
        )


class DataValidationConfig(StageConfig):
    def __init__(self, c):
        super().__init__(c, "data_validation")


class DataTransformationConfig(StageConfig):
    def __init__(self, c):
        super().__init__(c, "data_transformation")


class ModelTrainerConfig(StageConfig):
    def __init__(self, c):
        super().__init__(c, "model_trainer")

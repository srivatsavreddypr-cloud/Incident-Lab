from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DataIngestionArtifact:
    split_paths: dict
    manifest_path: Path
    feature_store_file_path: Path | None = None

    @property
    def trained_file_path(self):
        return self.split_paths["train"]

    @property
    def test_file_path(self):
        return self.split_paths["test"]

    @property
    def validation_file_path(self):
        return self.split_paths["validation"]


@dataclass(frozen=True)
class DataValidationArtifact:
    split_paths: dict
    report_path: Path
    validation_status: bool

    @property
    def valid_train_file_path(self):
        return self.split_paths["train"]

    @property
    def valid_test_file_path(self):
        return self.split_paths["test"]

    @property
    def valid_validation_file_path(self):
        return self.split_paths["validation"]


@dataclass(frozen=True)
class DataTransformationArtifact:
    transformed_paths: dict
    preprocessor_path: Path

    @property
    def transformed_train_file_path(self):
        return self.transformed_paths["train"]

    @property
    def transformed_test_file_path(self):
        return self.transformed_paths["test"]

    @property
    def transformed_object_file_path(self):
        return self.preprocessor_path


@dataclass(frozen=True)
class ModelTrainerArtifact:
    trained_model_file_path: Path
    report_path: Path
    selected_classifier: str
    selected_detector: str

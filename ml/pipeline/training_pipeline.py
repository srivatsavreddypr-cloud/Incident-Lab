from ml.entity.config_entity import (
    TrainingPipelineConfig,
    DataIngestionConfig,
    DataValidationConfig,
    DataTransformationConfig,
    ModelTrainerConfig,
)
from ml.components.data_ingestion import DataIngestion
from ml.components.data_validation import DataValidation
from ml.components.data_transformation import DataTransformation
from ml.components.model_trainer import ModelTrainer
from ml.exception.exception import IncidentMLException
from ml.logging.logger import get_logger
from ml.utils.main_utils.utils import save_json


class TrainingPipeline:
    def __init__(self, config=None):
        self.config = config or TrainingPipelineConfig()
        self.training_pipeline_config = self.config
        self.data_ingestion_config = DataIngestionConfig(self.config)
        self.data_validation_config = DataValidationConfig(self.config)
        self.data_transformation_config = DataTransformationConfig(self.config)
        self.model_trainer_config = ModelTrainerConfig(self.config)

    def start_data_ingestion(self):
        return DataIngestion(self.data_ingestion_config).initiate_data_ingestion()

    def start_data_validation(self, artifact):
        return DataValidation(
            artifact, self.data_validation_config
        ).initiate_data_validation()

    def start_data_transformation(self, artifact):
        return DataTransformation(
            artifact, self.data_transformation_config
        ).initiate_data_transformation()

    def start_model_trainer(self, artifact):
        return ModelTrainer(
            artifact, self.model_trainer_config
        ).initiate_model_trainer()

    def run_pipeline(self):
        logger = get_logger(self.config.artifact_dir / "training.log")
        stage = "data_ingestion"
        status = self.config.artifact_dir / "status.json"
        try:
            save_json(status, {"status": "running", "run_id": self.config.run_id})
            logger.info("Starting %s", stage)
            # Follow the four stages in order. Each returns files for the next stage.
            ingestion_artifact = self.start_data_ingestion()

            stage = "data_validation"
            logger.info("Starting %s", stage)
            validation_artifact = self.start_data_validation(ingestion_artifact)

            stage = "data_transformation"
            logger.info("Starting %s", stage)
            transformation_artifact = self.start_data_transformation(validation_artifact)

            stage = "model_trainer"
            logger.info("Starting %s", stage)
            artifact = self.start_model_trainer(transformation_artifact)
            save_json(
                status,
                {
                    "status": "completed",
                    "classifier": artifact.selected_classifier,
                    "detector": artifact.selected_detector,
                    "model": str(artifact.trained_model_file_path),
                    "report": str(artifact.report_path),
                },
            )
            logger.info("Completed")
            return artifact
        except Exception as exc:
            save_json(
                status,
                {
                    "status": "failed",
                    "stage": stage,
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                },
            )
            logger.exception("Failure in %s", stage)
            raise IncidentMLException(stage, exc) from exc
        finally:
            for handler in list(logger.handlers):
                handler.close()
                logger.removeHandler(handler)

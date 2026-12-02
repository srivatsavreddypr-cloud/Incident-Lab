import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from ml.entity.config_entity import (TrainingPipelineConfig,DataIngestionConfig,DataValidationConfig,DataTransformationConfig)
from ml.components.data_ingestion import DataIngestion
from ml.components.data_validation import DataValidation
from ml.components.data_transformation import DataTransformation
from ml.pipeline.training_pipeline import TrainingPipeline
from ml.pipeline.prediction_pipeline import Models
from ml.exception.exception import IncidentMLException
from ml.utils.main_utils.utils import read_json,save_json
from ml.utils.ml_utils.model.estimator import make_classifier,make_detector
from ml.constant.training_pipeline import CORE_CLASSIFIERS,DETECTORS
from incidentlab.simulator import simulate

class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        self.cfg=TrainingPipelineConfig(artifact_root=root/'runs',model_path=root/'final/model.joblib',
            train_episodes=35,validation_episodes=35,test_episodes=35,
            classifiers=('logistic_regression','decision_tree'),detectors=('isolation_forest',))
    def ingest(self):return DataIngestion(DataIngestionConfig(self.cfg)).initiate_data_ingestion()
    def test_ingestion_split_ids_are_disjoint(self):
        artifact=self.ingest()
        ids=[{r['episode_id'] for r in read_json(p)} for p in artifact.split_paths.values()]
        self.assertEqual(len(set.union(*ids)),sum(map(len,ids)))
    def test_schema_and_overlap_fail_with_report(self):
        artifact=self.ingest();train=read_json(artifact.split_paths['train']);test=read_json(artifact.split_paths['test'])
        test[0]=train[0];save_json(artifact.split_paths['test'],test)
        with self.assertRaises(ValueError):DataValidation(artifact,DataValidationConfig(self.cfg)).initiate_data_validation()
        report=read_json(self.cfg.artifact_dir/'data_validation/report.json')
        self.assertFalse(report['valid']);self.assertIn('duplicate',report['errors'][0])
    def test_truth_in_observation_rejected(self):
        artifact=self.ingest();rows=read_json(artifact.split_paths['train'])
        rows[0]['observation']['root']='database';save_json(artifact.split_paths['train'],rows)
        with self.assertRaises(ValueError):DataValidation(artifact,DataValidationConfig(self.cfg)).initiate_data_validation()
    def test_transform_preserves_incident_groups(self):
        artifact=self.ingest();valid=DataValidation(artifact,DataValidationConfig(self.cfg)).initiate_data_validation()
        out=DataTransformation(valid,DataTransformationConfig(self.cfg)).initiate_data_transformation()
        with np.load(out.transformed_paths['train']) as data:
            self.assertEqual(data['X'].shape[1],9)
            for gid in np.unique(data['groups']):
                mask=data['groups']==gid;self.assertEqual(mask.sum(),5);self.assertEqual(data['y'][mask].sum(),1)
    def test_full_pipeline_publishes_loadable_models(self):
        result=TrainingPipeline(self.cfg).run_pipeline()
        self.assertTrue(self.cfg.model_path.exists())
        model=Models.from_artifact(self.cfg.model_path)
        result_inference=model.investigate(simulate(500,'pool_exhaustion').observation)
        self.assertEqual(len(result_inference['ranking']),5)
        report=read_json(result.report_path)
        self.assertEqual(set(report['models']['classifiers']),set(self.cfg.classifiers))
        winner=max(self.cfg.classifiers,key=lambda n:(report['models']['classifiers'][n]['validation']['root_top1_accuracy'],report['models']['classifiers'][n]['validation']['candidate_average_precision']))
        self.assertEqual(winner,result.selected_classifier)
        self.assertEqual(read_json(self.cfg.artifact_dir/'status.json')['status'],'completed')
    def test_failure_preserves_existing_published_model(self):
        self.cfg.model_path.parent.mkdir(parents=True);self.cfg.model_path.write_bytes(b'old model')
        with patch.object(TrainingPipeline,'start_data_validation',side_effect=ValueError('invalid schema')):
            with self.assertRaises(IncidentMLException) as error:TrainingPipeline(self.cfg).run_pipeline()
        self.assertEqual(error.exception.stage,'data_validation')
        self.assertEqual(self.cfg.model_path.read_bytes(),b'old model')
        self.assertEqual(read_json(self.cfg.artifact_dir/'status.json')['status'],'failed')
    def test_registered_core_estimators_are_real(self):
        for name in CORE_CLASSIFIERS:
            self.assertTrue(callable(make_classifier(name).fit))
        for name in DETECTORS:
            self.assertTrue(callable(make_detector(name).decision_function))
        with self.assertRaises(ValueError):make_classifier('made_up')
    def test_invalid_configuration_rejected(self):
        with self.assertRaises(ValueError):TrainingPipelineConfig(classifiers=('unknown',))
        with self.assertRaises(ValueError):TrainingPipelineConfig(train_episodes=1)

if __name__=='__main__':unittest.main()

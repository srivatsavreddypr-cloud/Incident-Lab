# Reading Incident Lab like your Pharmacy Store ML project

This refactor follows the actual `Disease-Prediction/disease_pred` package in your Pharmacy Store project. It keeps the same component/config/artifact/pipeline organization, with explicit stage methods and readable Python throughout `ml/`.

## Where the data comes from

Previously `DataIngestion` called `incidentlab.simulator.simulate()` independently for train, validation and test. It was generating local synthetic data, not downloading an internet dataset or reading customer orders. That source is now explicit and configurable:

| Source | Code that reads it | Contents |
|---|---|---|
| `simulator` (default) | `ml/data_access/incident_data.py: generate_simulator_records` | Synthetic labeled incident episodes |
| `json` | `read_json_records` | A JSON file chosen with `--source-path` |

Training uses only locally generated data or a saved JSON file. The shopping app still uses MySQL for orders and inventory; those tables are not the training dataset.

## Follow the same sequence as Pharmacy Store

1. `ml/entity/config_entity.py`: source, feature-store and split paths, seed, models and output locations.
2. `ml/components/data_ingestion.py`: `export_source_as_records()` → `export_data_into_feature_store()` → `split_data_as_train_test()` → `initiate_data_ingestion()`.
3. `ml/components/data_validation.py`: schema/topology/range/label checks, duplicate-episode checks, and `detect_dataset_drift()`.
4. `ml/components/data_transformation.py`: `transform_split()` produces candidate features, targets, groups and anomaly windows. `get_data_transformer_object()` exposes the train-only inspection scaler.
5. `ml/components/model_trainer.py`: `load_transformed_data()` → `train_model()` → `initiate_model_trainer()`. Candidate construction is in `ml/utils/ml_utils/model/estimator.py`; metrics are in `ml/utils/ml_utils/metric/classification_metric.py`.
6. `ml/pipeline/training_pipeline.py`: configured stages, progress logging, failed-stage reporting and artifact handoffs.
7. `ml/pipeline/prediction_pipeline.py`: loads the complete model bundle and investigates a new observation.
8. `ml/entity/artifact_entity.py`: named train/test/validation and preprocessor properties, plus model/report outputs.
9. `ml/logging`, `ml/exception`, `ml/constant`, `ml/utils`: shared support code.

## See an actual file being ingested

From the project root, activate your environment, then:

```sh
python -m ml.export_data --output data/incidents.json
python -m ml.train --source json --source-path data/incidents.json --models logistic_regression decision_tree --detectors isolation_forest --output-dir ml/experiments/json_demo
```

The exporter is explicitly synthetic. It writes a real input file so you can inspect it before training. It refuses to overwrite an existing file. The isolated output directory keeps your running app's selected model unchanged.

For direct demo generation:

```sh
python -m ml.train --source simulator --models core --output-dir ml/experiments/simulator_demo
```

## Data format and split

Every JSON record contains `episode_id` (unique string), `observation` (services, dependencies, telemetry, logs and deployments), and `truth` (active/root/onset and simulator metadata). Inspect the exported dataset for a complete example. Inputs must meet the existing fixed five-service, 36-window schema. Missing real-shop telemetry is not imputed into invented healthy values; it will fail validation.

`train_test_split` first holds out test incidents, then splits training/validation from the remainder. Root-service/healthy labels are stratified. All windows and services from one incident stay in one split. Duplicate IDs and identical observations are rejected before splitting. External datasets need enough examples of every class for stratification; insufficient data fails visibly.

Default proportions are 350 train : 105 validation : 140 test. For simulator input those are counts. For external sources they specify proportions of all input records. Model selection uses validation; test metrics are computed afterwards. The old separately generated, severity-shifted test distribution is no longer used, so historical model metrics should not be compared as if the datasets were unchanged.

## Inspect outputs

```text
artifacts/<run-id>/
  training.log
  status.json
  data_ingestion/
    feature_store/incidents.json
    ingested/train.json
    ingested/validation.json
    ingested/test.json
    manifest.json
  data_validation/
    report.json
    drift_report.json
  data_transformation/
    train.npz, validation.npz, test.npz
    preprocessor.joblib
    feature_schema.json
  model_trainer/
    models/
    model.joblib
    comparison.json
    leaderboard.csv
```

The source manifest records source type, record count, split counts, checksums and paths. Raw feature-store snapshots contain the source observations: only ingest data you are authorized to retain locally.

## Differences intentionally retained

- Nested incidents use JSON, not a symptom CSV. Feature arrays are exported later as NPZ.
- A separate validation set avoids choosing the best model using test results.
- No label encoder is fitted independently on test data. Candidate targets are fixed binary labels; service names retain their fixed mapping.
- Each estimator pipeline owns its train-fitted preprocessing. The separate inspection scaler must not be applied twice at prediction time.
- Drift uses per-incident aggregates and train-versus-validation KS flags. These exploratory flags are not a production drift guarantee or an automatic rejection rule.
- Local logs and comparison reports provide experiment tracking. No remote MLflow/S3 publication or credentials were copied from Pharmacy Store.
- All registered model families remain available. Optional XGBoost/LightGBM/CatBoost dependencies must be installed to request them; `core` avoids those extras.
- Publishing occurs only after successful training/evaluation. Existing deployed model files are not retrained or replaced by this code refactor.

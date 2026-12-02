Read [START_HERE.md](START_HERE.md) first for the simplified training flow and commands.

# Updated source and pipeline guide

See [PHARMACY_STYLE_GUIDE.md](PHARMACY_STYLE_GUIDE.md) for the current source configuration, explicit train/validation/test splitting, and Pharmacy Store code mapping. Historical benchmark results below describe earlier runs and are not results of this refactor.

# Incident Lab — pharmacy-style ML package

This package follows the architecture used by your pharmacy Disease-Prediction project: ingestion → validation → transformation → training, with typed configurations/artifacts, utilities, logging, exceptions, and a prediction pipeline.

```text
ml/
├── components/
│   ├── data_ingestion.py
│   ├── data_validation.py
│   ├── data_transformation.py
│   ├── features.py
│   └── model_trainer.py
├── entity/
│   ├── config_entity.py
│   └── artifact_entity.py
├── constant/training_pipeline/__init__.py
├── pipeline/
│   ├── training_pipeline.py
│   └── prediction_pipeline.py
├── utils/
│   ├── main_utils/utils.py
│   └── ml_utils/
│       ├── model/estimator.py
│       └── metric/classification_metric.py
├── logging/logger.py
├── exception/exception.py
├── artifacts/<run-id>/
│   ├── data_ingestion/            # Whole-episode JSON splits + SHA-256 manifest
│   ├── data_validation/           # Validation report; invalid input stops training
│   ├── data_transformation/       # NPZ feature arrays + train-fitted inspection scaler
│   ├── model_trainer/
│   │   ├── models/                # Every trained candidate
│   │   ├── model.joblib           # Selected inference bundle + no-graph ablation
│   │   ├── comparison.json
│   │   └── leaderboard.csv
│   ├── status.json
│   └── training.log
├── final_model/model.joblib       # Atomically published selected bundle
├── reports/model_comparison.json  # Stable report consumed by dashboard
└── train.py
```

## All supported models

**14 root-cause classifiers:** Logistic Regression, Gaussian Naive Bayes, KNN, kernel SVM, Decision Tree, Random Forest, Extra Trees, Gradient Boosting, Histogram Gradient Boosting, AdaBoost, MLP, XGBoost, LightGBM, and CatBoost.

**4 novelty/anomaly detectors:** Isolation Forest, Local Outlier Factor, One-Class SVM, and Elliptic Envelope.

“All” means all 18 models in this registry, not every algorithm in machine learning. Regression and clustering are not substitutes for this project's labeled root-cause ranking and healthy-only anomaly-detection tasks. All registered models are real implementations; no placeholder scores are supplied. Missing optional dependencies stop an all-model run explicitly.

## Install and train

From the project root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-ml.txt
bash scripts/train_all.sh
```

The script runs `python -m ml.train --models all`. On macOS it makes scikit-learn's bundled OpenMP runtime available to boosting libraries when present. If your sklearn wheel does not bundle OpenMP, install the platform's OpenMP runtime before running XGBoost/LightGBM. It does not modify system libraries.

Without optional boosting packages:

```bash
python -m ml.train --models core
```

This trains the 11 scikit-learn classifiers and all 4 anomaly detectors. Individual experiments can be isolated from the live model:

```bash
python -m ml.train --models logistic_regression random_forest \
  --detectors isolation_forest --output-dir ml/experiments/two_models
```

## Use the selected models

```bash
python -m incidentlab serve --model ml/final_model/model.joblib
```

This loads the saved detector, cause ranker, and separately fitted no-graph ranker without retraining. Only load trusted artifacts: joblib files can execute code. The model bundle includes training metadata and a version marker. Keep the same library versions as training when loading the bundled results.

For Python callers:

```python
from ml.pipeline.training_pipeline import TrainingPipeline
from ml.pipeline.prediction_pipeline import PredictionPipeline
from incidentlab.simulator import simulate

artifact = TrainingPipeline().run_pipeline()
model = PredictionPipeline.from_artifact(artifact.trained_model_file_path)
result = model.investigate(simulate(42).observation)
```

`python -m incidentlab serve` without `--model` preserves the original quick demo: an Isolation Forest plus histogram gradient boosting trained at startup. The all-model comparison is a separate experiment; it does not silently replace the default demo.

## Stage behavior

1. **Ingestion:** generates 350 training, 105 validation, and 140 test episodes from independent seeded streams. Each split includes faulty and healthy episodes. Test severity is shifted; underlying mechanisms remain shared.
2. **Validation:** checks schema, finite metric values, metric ranges, fixed topology, labels, clean baseline assumptions, whole-incident uniqueness, and absence of explicit root/fault labels in observations. A failed validation produces a report and blocks publication.
3. **Transformation:** computes nine ranking features and anomaly windows. All five candidate services from an incident stay in the same split. Model-specific scalers fit on training data only. The saved standalone scaler is for inspection; inference uses the complete estimator pipeline.
4. **Training:** fits every selected classifier on faulty training episodes, and every detector on the same train-only subsample of up to 4,000 healthy windows. Records train/validation metrics and warnings. Classifier selection uses validation root top-1 accuracy, then average precision as a tie-breaker. Detector selection uses validation balanced accuracy, then lower false-alert rate.
5. **Evaluation/publication:** only after selecting winners, evaluates every model on test incidents, fits the selected classifier's no-graph ablation on training data, saves all candidates and reports, and atomically publishes the selected bundle. No test-based tuning or automatic hyperparameter search is claimed.

Classifier F1/precision/recall are candidate-row metrics; top-k accuracy is the incident-level ranking metric. Detector balanced accuracy averages recall and specificity over whole episodes. These are different tasks and should not be compared on one shared score axis.

The dataset remains synthetic, with a tiny fixed topology and clean mechanism-specific logs. High scores do not imply production performance. The original rules baseline and 140-episode benchmark are preserved separately under the root `artifacts/benchmark.json`.

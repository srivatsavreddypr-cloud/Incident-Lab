# Start here: how ML training works

**The dataset is synthetic: this project generates it locally. It is not downloaded from the internet.** No training database or database password is needed.

Read these files in order:

| File | What it does |
|---|---|
| `data_access/incident_data.py` | Generates incidents or reads a JSON file. |
| `components/data_ingestion.py` | Saves the input, then calls `train_test_split`. |
| `components/data_validation.py` | Checks that values, labels and split boundaries are valid. |
| `components/data_transformation.py` | Converts incidents into numeric features and labels. |
| `components/model_trainer.py` | Fits models on train data, chooses using validation, measures results on test. |
| `pipeline/training_pipeline.py` | Runs these four steps in order. |
| `pipeline/prediction_pipeline.py` | Uses a trained model on a new incident. |

An **incident** is one example of the system behaving normally or having a fault. **Observation** means the measurements and logs; **truth** means the known label. A **feature** is a number the model uses. An **artifact** is a saved file from a pipeline stage. A **feature store** here is simply a saved JSON snapshot, not another database.

## Simple training command

From the project root, with your Python environment activated:

```sh
python -m ml.train --source simulator --models logistic_regression decision_tree --detectors isolation_forest --output-dir ml/experiments/learning_run
```

This starts with two classifiers and one anomaly detector so the flow is easier to follow. More registered models are still available with `--models core` or `--models all` (all requires optional model dependencies).

To inspect the dataset before training, use:

```sh
python -m ml.export_data --output data/incidents.json
python -m ml.train --source json --source-path data/incidents.json --models logistic_regression decision_tree --detectors isolation_forest --output-dir ml/experiments/learning_run
```

The exporter refuses to overwrite an existing file. If `data/incidents.json` already exists, reuse it in the second command.

New runs save the input in `data_ingestion/feature_store/incidents.json` and the three splits in `data_ingestion/ingested/`, under a timestamped artifacts directory. Entire incidents stay together to prevent train/test leakage. The same seed and code reproduce the same data. Shopping activity does not automatically retrain this model.

The GenAI code has a different purpose: retrieve runbooks and explain evidence using a configured existing LLM, or an explicit offline template. It does not train an LLM. See `generative_ai/README.md`.

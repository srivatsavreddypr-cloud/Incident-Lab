from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIPELINE_NAME = "IncidentRootCause"
SEED = 71
CORE_CLASSIFIERS = (
    "logistic_regression",
    "gaussian_nb",
    "knn",
    "svm",
    "decision_tree",
    "random_forest",
    "extra_trees",
    "gradient_boosting",
    "hist_gradient_boosting",
    "adaboost",
    "mlp",
)
EXTRA_CLASSIFIERS = ("xgboost", "lightgbm", "catboost")
CLASSIFIERS = CORE_CLASSIFIERS + EXTRA_CLASSIFIERS
DETECTORS = (
    "isolation_forest",
    "local_outlier_factor",
    "one_class_svm",
    "elliptic_envelope",
)

"""Every registered model has an executable factory; optional imports fail explicitly."""

from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import GaussianNB
from sklearn.neighbors import KNeighborsClassifier, LocalOutlierFactor
from sklearn.svm import SVC, OneClassSVM
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import (
    RandomForestClassifier,
    ExtraTreesClassifier,
    GradientBoostingClassifier,
    HistGradientBoostingClassifier,
    AdaBoostClassifier,
    IsolationForest,
)
from sklearn.neural_network import MLPClassifier
from sklearn.covariance import EllipticEnvelope


def make_classifier(name, seed=71):
    factories = {
        "logistic_regression": lambda: make_pipeline(
            StandardScaler(), LogisticRegression(max_iter=1500, random_state=seed)
        ),
        "gaussian_nb": lambda: make_pipeline(StandardScaler(), GaussianNB()),
        "knn": lambda: make_pipeline(
            StandardScaler(), KNeighborsClassifier(n_neighbors=7, weights="distance")
        ),
        "svm": lambda: make_pipeline(
            StandardScaler(), SVC(C=2, probability=True, random_state=seed)
        ),
        "decision_tree": lambda: DecisionTreeClassifier(
            max_depth=8, min_samples_leaf=4, random_state=seed
        ),
        "random_forest": lambda: RandomForestClassifier(
            n_estimators=100, min_samples_leaf=2, random_state=seed, n_jobs=1
        ),
        "extra_trees": lambda: ExtraTreesClassifier(
            n_estimators=100, min_samples_leaf=2, random_state=seed, n_jobs=1
        ),
        "gradient_boosting": lambda: GradientBoostingClassifier(
            n_estimators=100, max_depth=3, random_state=seed
        ),
        "hist_gradient_boosting": lambda: HistGradientBoostingClassifier(
            max_iter=90, max_leaf_nodes=12, l2_regularization=2, random_state=seed
        ),
        "adaboost": lambda: AdaBoostClassifier(
            n_estimators=100, learning_rate=0.5, random_state=seed
        ),
        "mlp": lambda: make_pipeline(
            StandardScaler(),
            MLPClassifier(hidden_layer_sizes=(48, 24), max_iter=500, random_state=seed),
        ),
    }
    if name in factories:
        return factories[name]()
    if name == "xgboost":
        from xgboost import XGBClassifier

        return XGBClassifier(
            n_estimators=100,
            max_depth=4,
            learning_rate=0.08,
            random_state=seed,
            n_jobs=1,
            eval_metric="logloss",
        )
    if name == "lightgbm":
        from lightgbm import LGBMClassifier

        return LGBMClassifier(
            n_estimators=100,
            max_depth=5,
            num_leaves=20,
            random_state=seed,
            n_jobs=1,
            verbosity=-1,
        )
    if name == "catboost":
        from catboost import CatBoostClassifier

        return CatBoostClassifier(
            iterations=100,
            depth=5,
            learning_rate=0.08,
            random_seed=seed,
            thread_count=1,
            verbose=False,
            allow_writing_files=False,
        )
    raise ValueError(f"Unknown classifier: {name}")


def make_detector(name, seed=71):
    factories = {
        "isolation_forest": lambda: IsolationForest(
            n_estimators=100, contamination=0.025, random_state=seed, n_jobs=1
        ),
        "local_outlier_factor": lambda: make_pipeline(
            StandardScaler(),
            LocalOutlierFactor(
                n_neighbors=25, novelty=True, contamination=0.025, n_jobs=1
            ),
        ),
        "one_class_svm": lambda: make_pipeline(
            StandardScaler(), OneClassSVM(nu=0.025, gamma="scale")
        ),
        "elliptic_envelope": lambda: make_pipeline(
            StandardScaler(), EllipticEnvelope(contamination=0.025, random_state=seed)
        ),
    }
    if name not in factories:
        raise ValueError(f"Unknown detector: {name}")
    return factories[name]()

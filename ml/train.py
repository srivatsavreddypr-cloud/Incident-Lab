"""Run from the project root: python -m ml.train --models all."""

import argparse
from ml.constant.training_pipeline import CLASSIFIERS, CORE_CLASSIFIERS, DETECTORS
from ml.entity.config_entity import TrainingPipelineConfig
from ml.pipeline.training_pipeline import TrainingPipeline


def main():
    p = argparse.ArgumentParser(
        description="Pharmacy-style staged incident ML training"
    )
    p.add_argument(
        "--source", choices=["simulator", "json"], default="simulator"
    )
    p.add_argument("--source-path", help="JSON array of complete labeled incidents")
    p.add_argument(
        "--models", nargs="+", default=["all"], help="all, core, or named classifiers"
    )
    p.add_argument("--detectors", nargs="+", choices=DETECTORS, default=list(DETECTORS))
    p.add_argument("--train-episodes", type=int, default=350)
    p.add_argument("--validation-episodes", type=int, default=105)
    p.add_argument("--test-episodes", type=int, default=140)
    p.add_argument(
        "--output-dir",
        type=str,
        help="Isolate run artifacts and final_model under this directory",
    )
    args = p.parse_args()
    # Choose a model list without nested conditional expressions.
    if args.models == ["all"]:
        names = CLASSIFIERS
    elif args.models == ["core"]:
        names = CORE_CLASSIFIERS
    else:
        names = tuple(args.models)
    kwargs = {}
    if args.output_dir:
        from pathlib import Path

        root = Path(args.output_dir)
        kwargs = {
            "artifact_root": root / "artifacts",
            "model_path": root / "final_model/model.joblib",
        }
    try:
        cfg = TrainingPipelineConfig(
            data_source=args.source,
            source_path=args.source_path,
            classifiers=names,
            detectors=tuple(args.detectors),
            train_episodes=args.train_episodes,
            validation_episodes=args.validation_episodes,
            test_episodes=args.test_episodes,
            **kwargs,
        )
    except ValueError as exc:
        p.error(str(exc))
    result = TrainingPipeline(cfg).run_pipeline()
    print(
        f"Selected classifier: {result.selected_classifier}\nSelected detector: {result.selected_detector}\nReport: {result.report_path}\nPublished: {cfg.model_path}"
    )


if __name__ == "__main__":
    main()

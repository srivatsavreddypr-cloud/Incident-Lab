"""Create an explicit demo input file: python -m ml.export_data --output data/incidents.json."""

import argparse
from pathlib import Path
from ml.data_access.incident_data import IncidentData
from ml.entity.config_entity import TrainingPipelineConfig
from ml.utils.main_utils.utils import save_json


def main():
    parser = argparse.ArgumentParser(
        description="Export labeled synthetic incidents; does not train a model"
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error(
            "Output already exists; choose another filename to preserve your data"
        )
    records = IncidentData(TrainingPipelineConfig()).generate_simulator_records()
    save_json(args.output, records)
    print(f"Exported {len(records)} synthetic incidents to {args.output}")


if __name__ == "__main__":
    main()

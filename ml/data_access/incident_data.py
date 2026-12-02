"""Read complete labeled incidents, rather than individual telemetry windows."""

import numpy as np
from incidentlab.simulator import FAULTS, simulate
from ml.utils.main_utils.utils import read_json


class IncidentData:
    def __init__(self, config):
        self.config = config

    def generate_simulator_records(self):
        """Demo source: simulator -> one pool of labeled incidents, before splitting."""
        cfg = self.config
        count = cfg.train_episodes + cfg.validation_episodes + cfg.test_episodes
        rng = np.random.default_rng(cfg.seed)
        seeds = set()
        records = []
        for index in range(count):
            seed = int(rng.integers(0, 2**53))
            while seed in seeds:
                seed = int(rng.integers(0, 2**53))
            seeds.add(seed)
            fault = list(FAULTS)[index % len(FAULTS)]
            episode = simulate(seed, fault, severity=float(rng.uniform(0.45, 1.6)))
            records.append(
                {
                    "episode_id": str(seed),
                    "observation": episode.observation,
                    "truth": episode.truth,
                }
            )
        return records

    def read_json_records(self):
        """Read the JSON array supplied through --source-path."""
        return read_json(self.config.source_path)

    def read_records(self):
        # The default data is generated locally. Nothing is downloaded.
        if self.config.data_source == "simulator":
            records = self.generate_simulator_records()
        elif self.config.data_source == "json":
            records = self.read_json_records()
        else:
            raise ValueError("Choose simulator or json as the data source")
        if not isinstance(records, list) or not records:
            raise ValueError(
                "Source must contain a nonempty JSON array of labeled incidents"
            )
        return records

"""The GenAI knowledge source is a local JSON runbook collection."""

import json
from generative_ai.entity.config_entity import RunbookIngestionConfig


class RunbookData:
    def __init__(self, config=None):
        self.config = config or RunbookIngestionConfig()

    def read_runbooks(self):
        records = json.loads(self.config.source_path.read_text())
        required = {"id", "title", "symptoms", "procedure", "action"}
        if not isinstance(records, list) or not records:
            raise ValueError("Runbooks must be a nonempty list")
        ids = set()
        for row in records:
            if not required.issubset(row) or row["id"] in ids:
                raise ValueError("Invalid or duplicate runbook")
            ids.add(row["id"])
        return records

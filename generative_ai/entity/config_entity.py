"""Source configuration for runbooks. LLM settings remain environment-only."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RunbookIngestionConfig:
    source_path: Path = Path(__file__).resolve().parents[1] / "runbooks.json"

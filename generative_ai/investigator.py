"""Stable entry point for the store and original dashboard."""

from generative_ai.pipeline.investigation_pipeline import InvestigationPipeline


class Investigator(InvestigationPipeline):
    """Backward-compatible name for the staged investigation pipeline."""


# Preserve the historical incidentlab.agent re-exports.
from generative_ai.components.runbook_retrieval import Retriever, RUNBOOKS
from generative_ai.components.report_generation import generate_report
from generative_ai.components.report_validation import validate_report

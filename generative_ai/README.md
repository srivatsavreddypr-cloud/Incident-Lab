# Generative AI package

Separated from model training and classification:

```text
generative_ai/
├── investigator.py  # Bounded evidence/tool workflow and recovery-plan gates
├── retrieval.py     # TF-IDF runbook retrieval
├── generation.py    # Optional chat-completions provider adapter
├── validation.py    # Structured report and citation-ID checks
└── runbooks.json    # Procedures used as retrieval evidence
```

The investigator consumes an ML prediction pipeline through `models.investigate(observation)`. It collects telemetry/log/deployment evidence, retrieves runbooks, and optionally asks a configured LLM to synthesize a report. It never trains classification models.

From the project root:

```bash
export INCIDENT_LLM_URL='http://localhost:11434/v1/chat/completions'
export INCIDENT_LLM_MODEL='YOUR_INSTALLED_MODEL_NAME'
# Hosted providers require HTTPS and may require INCIDENT_LLM_API_KEY.
python -m incidentlab serve --model ml/final_model/model.joblib
```

Check **Use LLM** in the dashboard. Without a provider, the report is explicitly labeled as deterministic, not generative. Existing provider configuration and fallback behavior are unchanged by this restructuring. Citation-ID validation is not proof of semantic correctness. Generation cannot execute recovery commands or override human approval.

## Pharmacy-style organization

The GenAI code now has `data_access/`, `entity/`, `components/` and `pipeline/` directories, matching the staged organization of the ML project where applicable.

- `entity/config_entity.py`: explicit runbook JSON source path.
- `data_access/runbook_data.py`: reads and validates the local runbook collection.
- `components/evidence_collection.py`: gathers observed metrics, logs and deployments with evidence IDs.
- `components/runbook_retrieval.py`: TF-IDF retrieval over those runbooks.
- `components/report_generation.py`: calls a configured existing LLM using environment settings.
- `components/report_validation.py`: checks report structure and allowed evidence references.
- `pipeline/investigation_pipeline.py`: orchestrates ML diagnosis, evidence, retrieval, bounded planning, report generation and fallback.
- `investigator.py`, `generation.py`, `retrieval.py`, `validation.py`: compatibility imports for the existing app.

GenAI sources are `generative_ai/runbooks.json` and the current incident's observed evidence. LLM configuration remains `INCIDENT_LLM_URL`, `INCIDENT_LLM_MODEL`, and optional `INCIDENT_LLM_API_KEY`. There is no LLM training or train/test split here: this is retrieval and inference using an existing model. Offline reporting remains an explicit deterministic template. This refactor was regression-tested with the mock provider; it does not claim a live LLM evaluation.

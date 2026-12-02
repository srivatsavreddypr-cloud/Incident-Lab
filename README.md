# Incident Lab

An executable portfolio project combining **anomaly detection, dependency-aware root-cause ranking, retrieval, optional generative AI, and approved recovery** in a reproducible service simulation.

## Separate ML and generative AI packages

The ML package now follows the pharmacy project's component/entity/pipeline structure. See [ML guide](ml/README.md) and [Generative AI guide](generative_ai/README.md).

- `ml/`: ingestion, validation, transformation, 14 classification models, 4 anomaly detectors, training/prediction pipelines, metrics, utilities, logging, and exceptions.
- `generative_ai/`: investigation workflow, runbook retrieval, provider integration, and response validation.
- `incidentlab/`: simulator, dashboard/API, and audit storage. Its former `ml.py` and `agent.py` modules are compatibility exports only.

All 18 registered models were trained. The selected bundle is included in `ml/final_model/model.joblib`, and measured results are in `ml/reports/model_comparison.json`. Open **ML models** in the dashboard to compare them. The original benchmark remains a separate experiment with different splits; do not mix its metrics with the new comparison.

To use the trained winners:

```bash
python -m incidentlab serve --model ml/final_model/model.joblib
```

To train all models from scratch after installing `requirements-ml.txt`:

```bash
bash scripts/train_all.sh
```

## Run it

Python 3.11 or newer is required. From this project directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m incidentlab serve
```

Open **http://127.0.0.1:8765**. Choose a scenario, inject it, click **Investigate**, review the evidence, and approve the sandbox recovery. The default seed (42) and pool-exhaustion scenario provide a complete demonstration.

The project runs without an API key. In that mode the report is an explicit **deterministic evidence template, not LLM-generated text**. Without `--model`, the original demo models train deterministically at startup. With `--model`, a trusted local joblib bundle is loaded without retraining. Port conflicts can be resolved with `--port 8877`.

## What's implemented

- Five-service dependency simulation: gateway → checkout → inventory/payment → database.
- Seven scenarios: slow queries, pool exhaustion, memory leaks, downstream timeouts, bad deployments, healthy traffic spikes, and healthy baseline.
- Time-series telemetry with upstream failure propagation, observed logs, and deployment events.
- Isolation Forest anomaly detector trained on healthy episodes; three consecutive anomalous windows required.
- Gradient-boosted cause ranking using telemetry deltas, dependency features, deployment observations, and latency changes.
- Separately trained model without graph features for a meaningful ablation comparison.
- TF-IDF runbook retrieval and a bounded investigation workflow that collects metrics, logs, and changes for the leading suspects.
- Optional OpenAI-compatible LLM synthesis with structured output and citation-ID validation.
- Abstention, fixed action allowlist, explicit one-use approval, and post-intervention verification.
- Responsive dashboard with latency charts, service topology, evidence ledger, tool trace, benchmark, and SQLite audit history.
- Repeatable benchmark and automated tests.

## Enable actual generative AI

Configure a provider implementing the chat-completions protocol, or a compatible local inference server. These are shell environment variables, not browser fields. A `.env` file is not automatically loaded.

```bash
export INCIDENT_LLM_URL='http://localhost:11434/v1/chat/completions'
export INCIDENT_LLM_MODEL='YOUR_INSTALLED_MODEL_NAME'
# For a hosted provider, use its HTTPS chat-completions URL and set:
# export INCIDENT_LLM_API_KEY='YOUR_KEY'
python -m incidentlab serve
```

Select **Use LLM** in the dashboard. The server sends the synthetic evidence, model ranking, and retrieved runbooks to the configured provider. The request uses `messages`, `max_tokens`, `temperature`, and `response_format: {"type":"json_object"}`. Provider/model support for those fields varies. Unsupported responses, invalid citations, timeouts, and missing configuration fall back to the deterministic report and are labeled accordingly.

The LLM produces the narrative and hypotheses. It cannot execute tools, change the allowlist, or bypass recovery approval. Investigation tool selection and recovery planning are bounded Python logic. This is **not an unrestricted autonomous agent**. No live model or paid provider was used in the included benchmark; the integration was tested with mocked protocol responses.

## Reproduce results

```bash
python -m unittest discover -s tests -v
python -m incidentlab benchmark --episodes 140
```

The benchmark writes `artifacts/benchmark.json`. The dashboard reads that file. Training uses seeds starting at 710000; benchmark episode seeds are 900000–900139 and fault severities shift outside much of the training range. Full training metadata and per-episode predictions are included.

Measured on the included 140-episode run (100 faulty, 40 healthy):

| Method | Fault detection recall | Healthy episodes falsely flagged | Root top-1 | Root top-3 |
|---|---:|---:|---:|---:|
| Rules baseline | 99% | 0/40 | 100% | 100% |
| ML without graph features | 100% | 5/40 | 98% | 100% |
| ML with graph features | 100% | 5/40 | 100% | 100% |

98 recovery actions were proposed and all 98 verified successfully in the simulator. The system abstained from planning on 2 faulty episodes. **The simple rules baseline is highly competitive and has fewer false alerts. These results do not establish that ML is superior.** The fixed fault mechanisms and clean logs make this a deliberately inspectable starting benchmark, not a production performance claim.

## Architecture

```mermaid
flowchart LR
  S[Seeded fault simulator] --> O[Observed telemetry / logs / changes]
  O --> D[Healthy-only anomaly detector]
  O --> R[Dependency-aware cause ranker]
  D --> I[Bounded investigator]
  R --> I
  I --> T[Runbook retrieval]
  T --> G[Optional LLM / offline report]
  I --> P[Evidence and abstention gates]
  P --> H[One-use human approval]
  H --> A[Allowlisted simulator intervention]
  A --> V[Post-action health verification]
  I --> DB[(SQLite audit)]
  V --> DB
```

Ground truth is available to training, the benchmark evaluator, and the simulation actuator. It is not passed to the investigator or ranker. The browser chooses the injection scenario for demonstration, but the investigation API receives only the incident ID.

## Project map

- `incidentlab/simulator.py`: reproducible fault generation and counterfactual interventions.
- `ml/`: modular model training, validation, metrics, and prediction; `incidentlab/ml.py` preserves old imports.
- `generative_ai/`: retrieval, investigation tools, evidence gates, and LLM adapter; `incidentlab/agent.py` preserves old imports.
- `incidentlab/server.py`: loopback HTTP server, application state, approval boundaries.
- `incidentlab/storage.py`: SQLite audit store.
- `incidentlab/benchmark.py`: disjoint-episode benchmark and ablations.
- `incidentlab/static/`: dashboard; no external scripts, fonts, or CDN dependencies.
- `tests/test_system.py`: modeling, intervention, validation, provider, and state-boundary tests.
- `docs/ARCHITECTURE.md`: design decisions, API contract, and threat boundaries.
- `docs/MODEL_CARD.md`: data, metrics, limitations, and evaluation gaps.
- `docs/INTERVIEW_GUIDE.md`: a demo script and technical discussion prompts.
- `docs/VALIDATION.md`: executed checks, optional UI/HTTP tests, and unverified boundaries.

## Important scope boundaries

This is a **local research and portfolio application**, not a production SRE platform. The five services are simulated inside Python; no Kubernetes services or real database workloads are started. Recovery reruns the same seeded episode with the fault removed if the correct intervention was selected. It does not measure real repair time or rolling restart behavior.

The initial eight windows are assumed healthy. Single faults, fixed topology, and deterministic log vocabularies make the evaluation easier than production. Model scores are not calibrated probabilities. Citation validation checks IDs, not semantic entailment. No LLM-only baseline, real incident corpus, LLM factuality benchmark, GPU training, GNN, RL policy, or online learning is claimed.

The server intentionally binds only to loopback and has no production identity system. Incident objects are kept in memory (up to 100); audit history persists locally. Do not expose this development server on a public interface. See the model card for the next experiments required to support stronger claims.


## Real shopping application

Common Goods adds persistent MySQL shopping, checkout, and live incident experiments. See [shopping/README.md](shopping/README.md) for setup, a step-by-step example, and evaluation limits. Run `python -m shopping --database mysql --port 8900` after installing `requirements-shop.txt`.

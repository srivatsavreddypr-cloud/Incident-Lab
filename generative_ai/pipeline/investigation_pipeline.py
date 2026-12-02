"""Bounded evidence collection and human-reviewable recovery planning."""

import time
import numpy as np
from incidentlab.simulator import METRICS
from generative_ai.components.runbook_retrieval import Retriever, RUNBOOKS
from generative_ai.components.evidence_collection import EvidenceCollection
from generative_ai.components.report_generation import generate_report
from generative_ai.components.report_validation import validate_report


class InvestigationPipeline:
    def __init__(self, models):
        self.models = models
        self.retriever = Retriever()

    def run(self, obs, use_llm=False):
        started = time.perf_counter()
        analysis = self.models.investigate(obs)
        trace, evidence = [], []

        def record(tool, args, result):
            trace.append(
                {
                    "step": len(trace) + 1,
                    "tool": tool,
                    "arguments": args,
                    "result": result,
                }
            )

        record(
            "score_telemetry",
            {},
            {"detected": analysis["detected"], "ranking": analysis["ranking"]},
        )
        evidence, suspects = EvidenceCollection().initiate_evidence_collection(
            obs, analysis, record
        )
        root = suspects[0]
        root_logs = [e for e in evidence if e["kind"] == "log" and e["service"] == root]
        query = (
            " ".join(e["message"] for e in root_logs)
            or "healthy traffic spike no errors"
        )
        books = self.retriever.search(query)
        record("retrieve_runbooks", {"query": query}, books)
        # Evidence sufficiency gate: no executable plan based only on a generated guess.
        can_plan = (
            not analysis["abstain"]
            and bool(root_logs)
            and books[0]["retrieval_score"] > 0.1
            and books[0]["action"] is not None
        )
        plan = (
            {
                "service": root,
                "action": books[0]["action"],
                "runbook_id": books[0]["id"],
                "evidence_ids": [e["id"] for e in evidence if e.get("service") == root],
                "requires_approval": True,
                "scope": "simulation only",
            }
            if can_plan
            else None
        )
        if not analysis["detected"]:
            summary = "No sustained anomaly detected. Continue monitoring; no recovery action proposed."
        elif not can_plan:
            summary = f"An anomaly was detected. {root} is the leading candidate, but evidence is insufficient for a recovery plan. Escalate for review."
        else:
            summary = f'{root} is the leading candidate. Observed logs match {books[0]["title"].lower()}. Review the evidence before approving {plan["action"]} in the simulator.'
        report = {
            "summary": summary,
            "hypotheses": [
                {
                    "service": root,
                    "explanation": "Leading candidate from telemetry and dependency features.",
                    "evidence_ids": [
                        e["id"] for e in evidence if e.get("service") == root
                    ],
                }
            ],
            "next_steps": [
                "Review telemetry and logs",
                "Approve a sandbox action only if evidence supports it",
            ],
        }
        generation = {
            "mode": "deterministic evidence template",
            "model": None,
            "status": "offline",
            "usage": None,
        }
        if use_llm:
            try:
                report, metadata = generate_report(analysis, evidence, books)
                generation.update(metadata)
            except Exception as exc:
                # Do not expose keys, endpoints, raw remote responses, or transport errors.
                generation.update(
                    {"status": "fallback", "error_type": type(exc).__name__}
                )
        return {
            "analysis": analysis,
            "evidence": evidence,
            "runbooks": books,
            "tool_trace": trace,
            "report": report,
            "plan": plan,
            "generation": generation,
            "elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
        }

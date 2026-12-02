"""Collect observed facts; label IDs make generated claims auditable."""

import numpy as np
from incidentlab.simulator import METRICS


class EvidenceCollection:
    def initiate_evidence_collection(self, obs, analysis, record):
        evidence = []
        suspects = [r["service"] for r in analysis["ranking"][:2]]
        for s in suspects:
            points = [t["services"][s] for t in obs["telemetry"]]
            means = {
                m: round(float(np.mean([p[m] for p in points[-6:]])), 4)
                for m in METRICS
            }
            eid = f"EV-{len(evidence)+1}"
            evidence.append(
                {"id": eid, "kind": "metrics", "service": s, "facts": means}
            )
            record("query_metrics", {"service": s, "last_windows": 6}, evidence[-1])
            entries = [l for l in obs["logs"] if l["service"] == s][-4:]
            for entry in entries:
                evidence.append({"id": f"EV-{len(evidence)+1}", "kind": "log", **entry})
            record("query_logs", {"service": s, "limit": 4}, entries)
        changes = [d for d in obs["deployments"] if d["service"] in suspects]
        for change in changes:
            evidence.append(
                {"id": f"EV-{len(evidence)+1}", "kind": "deployment", **change}
            )
        record("query_deployments", {"services": suspects}, changes)
        return evidence, suspects

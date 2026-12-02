from incidentlab.simulator import SERVICES


def validate_report(report, evidence_ids):
    if not isinstance(report, dict) or set(report) != {
        "summary",
        "hypotheses",
        "next_steps",
    }:
        raise ValueError("Invalid report fields")
    if not isinstance(report["summary"], str) or len(report["summary"]) > 4000:
        raise ValueError("Invalid summary")
    if (
        not isinstance(report["hypotheses"], list)
        or not 1 <= len(report["hypotheses"]) <= 5
    ):
        raise ValueError("Invalid hypotheses")
    for h in report["hypotheses"]:
        if not isinstance(h, dict) or set(h) != {
            "service",
            "explanation",
            "evidence_ids",
        }:
            raise ValueError("Invalid hypothesis fields")
        if (
            h["service"] not in SERVICES
            or not isinstance(h["explanation"], str)
            or len(h["explanation"]) > 2000
        ):
            raise ValueError("Invalid hypothesis")
        if (
            not isinstance(h["evidence_ids"], list)
            or not h["evidence_ids"]
            or any(
                not isinstance(e, str) or e not in evidence_ids
                for e in h["evidence_ids"]
            )
        ):
            raise ValueError("Invalid evidence references")
    if (
        not isinstance(report["next_steps"], list)
        or len(report["next_steps"]) > 8
        or any(not isinstance(s, str) or len(s) > 1000 for s in report["next_steps"])
    ):
        raise ValueError("Invalid next steps")
    # Citation existence is not semantic entailment. Report that limitation explicitly.
    return report

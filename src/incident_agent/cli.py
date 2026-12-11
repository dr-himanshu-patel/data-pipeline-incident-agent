"""Command-line demo: watch the agent investigate one incident end to end.

Usage:
    PYTHONPATH=src python -m incident_agent.cli --cause schema_drift --seed 7
    PYTHONPATH=src python -m incident_agent.cli --cause volume_collapse --approve
"""
from __future__ import annotations

import argparse
import json

from .agent import IncidentAgent
from .scenarios import ROOT_CAUSES, make_incident


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cause", choices=ROOT_CAUSES, default="schema_drift")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--approve", action="store_true",
                        help="simulate a human approving the proposed action")
    args = parser.parse_args()

    incident = make_incident(args.cause, args.seed)
    print(f"Incident {incident.incident_id} on pipeline '{incident.pipeline}'")
    print(f"Upstream: {incident.upstream_status} | DQ: {incident.dq_metrics}")
    for line in incident.logs:
        print(f"  log: {line}")
    for change in incident.schema_changes:
        print(f"  schema: {change}")
    print()

    agent = IncidentAgent(
        approver=(lambda i, p: True) if args.approve else None)
    result = agent.handle(incident)

    print(f"Diagnosis : {result.diagnosis.root_cause} "
          f"(confidence {result.diagnosis.confidence})")
    print(f"Proposal  : {result.proposal.action.value} "
          f"[risk={result.proposal.risk.value}, "
          f"approval_required={result.proposal.requires_approval}]")
    print(f"Rationale : {result.proposal.rationale}")
    print(f"Executed  : {result.executed} | Escalated: {result.escalated}")
    print("\nTrace:")
    for event in result.trace:
        print(f"  {event.step}. {event.kind}: {json.dumps(event.detail)}")


if __name__ == "__main__":
    main()

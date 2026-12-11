"""Incident-response agent.

Flow: investigate -> diagnose -> propose -> approval gate -> execute/escalate.

I kept the reasoning core deterministic for v1. It is easier to test,
and I wanted the safety parts (risk levels, approval, tracing) proven
before putting an LLM in the loop.

Rules I did not want to bend:
- medium/high-risk actions never run without explicit approval
- low-confidence diagnosis goes to a human instead of guessing
"""
from __future__ import annotations

from collections import defaultdict
from typing import Callable, Optional

from .models import (ACTION_RISK, ActionType, AgentResult, Diagnosis,
                     Evidence, Incident, ProposedAction, RiskLevel, TraceEvent)
from .scenarios import CORRECT_ACTION
from .tools import TOOLS, retrieve_runbook

CONFIDENCE_THRESHOLD = 0.55

# Approver receives the proposal and returns True to approve execution.
Approver = Callable[[Incident, ProposedAction], bool]


class IncidentAgent:
    def __init__(self, approver: Optional[Approver] = None,
                 confidence_threshold: float = CONFIDENCE_THRESHOLD):
        self.approver = approver
        self.confidence_threshold = confidence_threshold

    # -- investigation ---------------------------------------------------
    def _investigate(self, incident: Incident,
                     trace: list[TraceEvent]) -> list[Evidence]:
        evidence: list[Evidence] = []
        for tool in TOOLS:
            found = tool(incident)
            trace.append(TraceEvent(len(trace), "tool_call", {
                "tool": tool.__name__,
                "findings": [e.finding for e in found],
            }))
            evidence.extend(found)
        return evidence

    # -- diagnosis --------------------------------------------------------
    @staticmethod
    def _diagnose(evidence: list[Evidence]) -> Diagnosis:
        scores: dict[str, float] = defaultdict(float)
        for e in evidence:
            # Noisy-or combination: independent evidence compounds but
            # confidence stays bounded below 1.
            scores[e.supports] = 1 - (1 - scores[e.supports]) * (1 - e.weight)
        if not scores:
            return Diagnosis("unknown", 0.0, evidence, [])
        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        top_cause, top_score = ranked[0]
        return Diagnosis(top_cause, round(top_score, 3), evidence, ranked[1:])

    # -- main loop ---------------------------------------------------------
    def handle(self, incident: Incident) -> AgentResult:
        trace: list[TraceEvent] = []
        evidence = self._investigate(incident, trace)
        diagnosis = self._diagnose(evidence)
        trace.append(TraceEvent(len(trace), "diagnosis", {
            "root_cause": diagnosis.root_cause,
            "confidence": diagnosis.confidence,
            "alternatives": diagnosis.alternatives,
        }))

        # Low confidence -> escalate, never guess with production data.
        if diagnosis.confidence < self.confidence_threshold:
            proposal = ProposedAction(
                ActionType.ESCALATE,
                f"Confidence {diagnosis.confidence} below threshold "
                f"{self.confidence_threshold}; human diagnosis required.",
                RiskLevel.LOW, requires_approval=False)
            trace.append(TraceEvent(len(trace), "escalation",
                                    {"reason": proposal.rationale}))
            return AgentResult(incident.incident_id, diagnosis, proposal,
                               executed=False, escalated=True, trace=trace)

        action = CORRECT_ACTION[diagnosis.root_cause]
        risk = ACTION_RISK[action]
        requires_approval = risk in (RiskLevel.MEDIUM, RiskLevel.HIGH)
        proposal = ProposedAction(
            action,
            f"{retrieve_runbook(diagnosis.root_cause)} "
            f"(confidence {diagnosis.confidence})",
            risk, requires_approval)
        trace.append(TraceEvent(len(trace), "proposal", {
            "action": action.value, "risk": risk.value,
            "requires_approval": requires_approval,
        }))

        if requires_approval:
            approved = bool(self.approver and self.approver(incident, proposal))
            trace.append(TraceEvent(len(trace), "approval",
                                    {"approved": approved,
                                     "approver_configured": self.approver is not None}))
            if not approved:
                trace.append(TraceEvent(len(trace), "escalation",
                                        {"reason": "approval not granted"}))
                return AgentResult(incident.incident_id, diagnosis, proposal,
                                   executed=False, escalated=True, trace=trace)

        # TODO: replace this mock with a real orchestrator call (dry-run first).
        # For now the important part is that we only reach here after the gate.
        trace.append(TraceEvent(len(trace), "execution",
                                {"action": action.value, "status": "submitted"}))
        return AgentResult(incident.incident_id, diagnosis, proposal,
                           executed=True, escalated=False, trace=trace)

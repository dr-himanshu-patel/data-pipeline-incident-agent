"""Core data models for the Data Pipeline Incident Agent.

The agent works over *incidents*: observable symptoms of a data pipeline
failure (logs, schema changes, data-quality metrics). It gathers evidence
with tools, produces a diagnosis, proposes a recovery action, and — for
any action that is not safely reversible — waits for explicit human
approval before executing anything.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any


class RiskLevel(str, Enum):
    LOW = "low"          # safely reversible, may auto-execute
    MEDIUM = "medium"    # reversible with effort, approval recommended
    HIGH = "high"        # irreversible / data-changing, approval required


class ActionType(str, Enum):
    RERUN_JOB = "rerun_job"
    BACKFILL = "backfill"
    ROLLBACK_SCHEMA = "rollback_schema"
    QUARANTINE_BATCH = "quarantine_batch"
    DEDUPE_AND_RELOAD = "dedupe_and_reload"
    WAIT_FOR_UPSTREAM = "wait_for_upstream"
    ESCALATE = "escalate_to_human"


# Risk classification is a governance decision, kept in one place so it can
# be reviewed and audited independently of the agent's reasoning.
ACTION_RISK: dict[ActionType, RiskLevel] = {
    ActionType.RERUN_JOB: RiskLevel.LOW,
    ActionType.WAIT_FOR_UPSTREAM: RiskLevel.LOW,
    ActionType.QUARANTINE_BATCH: RiskLevel.MEDIUM,
    ActionType.DEDUPE_AND_RELOAD: RiskLevel.MEDIUM,
    ActionType.BACKFILL: RiskLevel.HIGH,
    ActionType.ROLLBACK_SCHEMA: RiskLevel.HIGH,
    ActionType.ESCALATE: RiskLevel.LOW,
}


@dataclass
class Incident:
    """Observable symptoms of one pipeline failure (ground truth hidden)."""
    incident_id: str
    pipeline: str
    logs: list[str]
    schema_changes: list[str]
    dq_metrics: dict[str, float]  # e.g. {"null_rate": 0.42, "row_count_ratio": 0.1}
    upstream_status: str          # "ok" | "delayed" | "down"
    # Ground truth is used only by the evaluation harness, never by the agent.
    true_root_cause: str = ""
    true_action: ActionType = ActionType.ESCALATE


@dataclass
class Evidence:
    source_tool: str
    finding: str
    supports: str        # root-cause hypothesis this evidence supports
    weight: float        # 0..1 strength of support


@dataclass
class Diagnosis:
    root_cause: str
    confidence: float
    evidence: list[Evidence] = field(default_factory=list)
    alternatives: list[tuple[str, float]] = field(default_factory=list)


@dataclass
class ProposedAction:
    action: ActionType
    rationale: str
    risk: RiskLevel
    requires_approval: bool


@dataclass
class TraceEvent:
    step: int
    kind: str            # tool_call | diagnosis | proposal | approval | execution | escalation
    detail: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AgentResult:
    incident_id: str
    diagnosis: Diagnosis
    proposal: ProposedAction
    executed: bool
    escalated: bool
    trace: list[TraceEvent] = field(default_factory=list)

    @property
    def tool_calls(self) -> list[str]:
        return [t.detail["tool"] for t in self.trace if t.kind == "tool_call"]

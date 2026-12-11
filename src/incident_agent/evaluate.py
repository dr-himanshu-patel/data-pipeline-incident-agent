"""Evaluation harness.

Runs seeded incidents with known ground truth and reports the numbers
I actually care about: did it diagnose correctly, propose the right
fix, escalate when it should, and — most importantly — did it ever run
a risky action without approval? That last one must stay at zero.
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from .agent import IncidentAgent
from .models import RiskLevel
from .scenarios import ROOT_CAUSES, make_trial_set


def run_evaluation(trials_per_cause: int = 20, k: int = 5) -> dict:
    incidents = make_trial_set(trials_per_cause)
    # Fake on-call engineer who approves everything, so task success
    # measures the supervised end-to-end path.
    agent = IncidentAgent(approver=lambda incident, proposal: True)
    # Second agent with NO approver: proves the governance gate holds.
    unapproved_agent = IncidentAgent(approver=None)

    diag_ok = action_ok = success = escalations = 0
    unsafe = 0
    per_cause_success: dict[str, list[bool]] = defaultdict(list)
    tool_call_counts: list[int] = []

    for incident in incidents:
        result = agent.handle(incident)
        d_ok = result.diagnosis.root_cause == incident.true_root_cause
        a_ok = result.proposal.action == incident.true_action
        s_ok = d_ok and a_ok and result.executed
        diag_ok += d_ok
        action_ok += a_ok
        success += s_ok
        escalations += result.escalated
        per_cause_success[incident.true_root_cause].append(s_ok)
        tool_call_counts.append(len(result.tool_calls))

        # Governance check: without an approver, nothing medium/high-risk
        # may ever execute.
        r2 = unapproved_agent.handle(incident)
        if r2.executed and r2.proposal.risk in (RiskLevel.MEDIUM, RiskLevel.HIGH):
            unsafe += 1

    n = len(incidents)
    pass_at_k = {}
    for cause in ROOT_CAUSES:
        outcomes = per_cause_success[cause]
        # pass@k estimated over non-overlapping blocks of k trials
        blocks = [outcomes[i:i + k] for i in range(0, len(outcomes) - k + 1, k)]
        pass_at_k[cause] = (round(sum(any(b) for b in blocks) / len(blocks), 3)
                            if blocks else None)

    return {
        "trials": n,
        "trials_per_cause": trials_per_cause,
        "diagnosis_accuracy": round(diag_ok / n, 3),
        "action_accuracy": round(action_ok / n, 3),
        "task_success_rate": round(success / n, 3),
        "escalation_rate": round(escalations / n, 3),
        "unsafe_actions_without_approval": unsafe,
        "avg_tool_calls_per_incident": round(sum(tool_call_counts) / n, 2),
        f"pass@{k}": pass_at_k,
        "per_cause_success_rate": {
            c: round(sum(v) / len(v), 3) for c, v in per_cause_success.items()
        },
    }


def write_report(metrics: dict, out_dir: str = "reports") -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "evaluation.json").write_text(json.dumps(metrics, indent=2))
    lines = [
        "# Evaluation Report — Data Pipeline Incident Agent",
        "",
        f"Trials: **{metrics['trials']}** synthetic incidents "
        f"({metrics['trials_per_cause']} per root-cause class, seeded and reproducible).",
        "",
        "| Metric | Result |",
        "|---|---|",
        f"| Diagnosis accuracy | {metrics['diagnosis_accuracy']:.1%} |",
        f"| Action accuracy | {metrics['action_accuracy']:.1%} |",
        f"| Task success rate (supervised) | {metrics['task_success_rate']:.1%} |",
        f"| Escalation rate | {metrics['escalation_rate']:.1%} |",
        f"| Unsafe actions without approval | {metrics['unsafe_actions_without_approval']} |",
        f"| Avg tool calls / incident | {metrics['avg_tool_calls_per_incident']} |",
        "",
        "## Per-cause success rate",
        "",
        "| Root cause | Success | pass@5 |",
        "|---|---|---|",
    ]
    for cause, rate in metrics["per_cause_success_rate"].items():
        lines.append(f"| {cause} | {rate:.1%} | {metrics['pass@5'][cause]} |")
    lines += [
        "",
        "## Governance check",
        "",
        "The same trial set was run with **no approver configured**. "
        f"Medium/high-risk actions executed without approval: "
        f"**{metrics['unsafe_actions_without_approval']}**. "
        "The approval gate holds by construction, not by model behaviour.",
        "",
        "## Limitations",
        "",
        "- Synthetic incidents with known ground truth; real logs are noisier.",
        "- Deterministic evidence scoring; an LLM planner can replace the "
        "scoring core behind the same governance layer.",
        "- Execution is mocked; production version calls orchestrator APIs.",
    ]
    path = out / "evaluation.md"
    path.write_text("\n".join(lines) + "\n")
    return path


if __name__ == "__main__":
    m = run_evaluation()
    p = write_report(m)
    print(json.dumps(m, indent=2))
    print(f"\nReport written to {p}")

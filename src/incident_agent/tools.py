"""Diagnostic tools.

Each tool looks at one evidence source and returns Evidence objects.
All tools are read-only on purpose: investigation should be free,
state changes should not be.

In a real deployment these would call the log store, schema registry,
DQ framework, etc. Here they read the synthetic incident so the whole
thing runs offline and reproducibly.
"""
from __future__ import annotations

from .models import Evidence, Incident

RUNBOOKS = {
    "schema_drift": "Runbook RB-101: type-change cast failures -> rollback schema, replay batch.",
    "null_spike_upstream": "Runbook RB-102: null-rate breach -> quarantine batch, notify source owner.",
    "late_upstream_data": "Runbook RB-103: missing partition + upstream delay -> wait, do not backfill.",
    "duplicate_records": "Runbook RB-104: replay duplicates -> dedupe on primary key and reload.",
    "volume_collapse": "Runbook RB-105: partial upstream output -> backfill missing window after fix.",
    "transient_job_failure": "Runbook RB-106: executor/infra loss with healthy inputs -> safe rerun.",
}


def search_logs(incident: Incident) -> list[Evidence]:
    ev: list[Evidence] = []
    text = "\n".join(incident.logs).lower()
    rules = [
        ("cast failure", "schema_drift", 0.9),
        ("null check failed", "null_spike_upstream", 0.85),
        ("partition not found", "late_upstream_data", 0.85),
        ("duplicates detected", "duplicate_records", 0.9),
        ("below 7-day baseline", "volume_collapse", 0.85),
        ("executor lost", "transient_job_failure", 0.9),
        ("connection reset", "transient_job_failure", 0.8),
        ("spot instance reclaimed", "transient_job_failure", 0.9),
    ]
    for needle, cause, weight in rules:
        if needle in text:
            ev.append(Evidence("search_logs", f"log contains '{needle}'", cause, weight))
    return ev


def inspect_schema(incident: Incident) -> list[Evidence]:
    if incident.schema_changes:
        return [Evidence("inspect_schema",
                         f"schema changes: {incident.schema_changes}",
                         "schema_drift", 0.95)]
    return [Evidence("inspect_schema", "no schema changes detected",
                     "transient_job_failure", 0.2)]


def run_dq_checks(incident: Incident) -> list[Evidence]:
    ev: list[Evidence] = []
    dq = incident.dq_metrics
    if dq.get("null_rate", 0) > 0.1:
        ev.append(Evidence("run_dq_checks", f"null_rate={dq['null_rate']}",
                           "null_spike_upstream", 0.9))
    if dq.get("duplicate_rate", 0) > 0.05:
        ev.append(Evidence("run_dq_checks", f"duplicate_rate={dq['duplicate_rate']}",
                           "duplicate_records", 0.9))
    ratio = dq.get("row_count_ratio", 1.0)
    if ratio < 0.2 and incident.upstream_status == "ok" and not incident.schema_changes:
        ev.append(Evidence("run_dq_checks", f"row_count_ratio={ratio}",
                           "volume_collapse", 0.85))
    if ratio > 1.1:
        ev.append(Evidence("run_dq_checks", f"row_count_ratio={ratio} (inflated)",
                           "duplicate_records", 0.5))
    return ev


def check_upstream(incident: Incident) -> list[Evidence]:
    if incident.upstream_status in ("delayed", "down"):
        return [Evidence("check_upstream",
                         f"upstream status: {incident.upstream_status}",
                         "late_upstream_data", 0.9)]
    return [Evidence("check_upstream", "upstream healthy",
                     "transient_job_failure", 0.15)]


def retrieve_runbook(root_cause: str) -> str:
    return RUNBOOKS.get(root_cause, "No runbook matched; escalate to on-call engineer.")


# The agent runs all of these before diagnosing. Cheap evidence first;
# I have seen too many incidents misdiagnosed from the first log line.
TOOLS = [search_logs, inspect_schema, run_dq_checks, check_upstream]

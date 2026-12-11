"""Synthetic incidents with known ground truth.

Six failure classes I kept seeing in pipeline work. Each generator
produces symptoms (logs, schema changes, DQ metrics) with seeded noise,
so trials vary but are reproducible. Ground truth is attached for the
evaluator only — the agent must not read it.
"""
from __future__ import annotations

import random

from .models import ActionType, Incident

ROOT_CAUSES = [
    "schema_drift",
    "null_spike_upstream",
    "late_upstream_data",
    "duplicate_records",
    "volume_collapse",
    "transient_job_failure",
]

# Correct recovery action per root cause (evaluation ground truth).
CORRECT_ACTION: dict[str, ActionType] = {
    "schema_drift": ActionType.ROLLBACK_SCHEMA,
    "null_spike_upstream": ActionType.QUARANTINE_BATCH,
    "late_upstream_data": ActionType.WAIT_FOR_UPSTREAM,
    "duplicate_records": ActionType.DEDUPE_AND_RELOAD,
    "volume_collapse": ActionType.BACKFILL,
    "transient_job_failure": ActionType.RERUN_JOB,
}

PIPELINES = ["orders_etl", "clickstream_ingest", "payments_daily", "inventory_sync"]


def _noise_logs(rng: random.Random, n: int) -> list[str]:
    pool = [
        "INFO heartbeat ok",
        "INFO checkpoint written",
        "DEBUG partition scan complete",
        "INFO metrics flushed",
        "WARN slow partition read (2.1s)",
    ]
    return [rng.choice(pool) for _ in range(n)]


def make_incident(root_cause: str, seed: int) -> Incident:
    rng = random.Random(seed)
    pipeline = rng.choice(PIPELINES)
    logs = _noise_logs(rng, rng.randint(1, 3))
    schema_changes: list[str] = []
    dq = {"null_rate": round(rng.uniform(0.0, 0.02), 3),
          "duplicate_rate": round(rng.uniform(0.0, 0.01), 3),
          "row_count_ratio": round(rng.uniform(0.95, 1.05), 3)}
    upstream = "ok"

    if root_cause == "schema_drift":
        col = rng.choice(["customer_id", "amount", "event_ts", "status"])
        schema_changes.append(f"column '{col}' type changed string -> int")
        logs += [f"ERROR cast failure on column {col}: invalid input syntax",
                 "ERROR job aborted during transform stage"]
        dq["row_count_ratio"] = round(rng.uniform(0.0, 0.2), 3)
    elif root_cause == "null_spike_upstream":
        col = rng.choice(["email", "postal_code", "device_id"])
        logs += [f"WARN null check failed for {col} on 38% of rows",
                 "INFO source file landed with partial columns"]
        dq["null_rate"] = round(rng.uniform(0.3, 0.55), 3)
    elif root_cause == "late_upstream_data":
        upstream = rng.choice(["delayed", "down"])
        logs += ["WARN upstream partition not found for expected window",
                 "INFO waiting on source watermark"]
        dq["row_count_ratio"] = round(rng.uniform(0.0, 0.1), 3)
    elif root_cause == "duplicate_records":
        logs += ["WARN primary key duplicates detected in staging",
                 "INFO source replayed last batch after retry"]
        dq["duplicate_rate"] = round(rng.uniform(0.15, 0.4), 3)
        dq["row_count_ratio"] = round(rng.uniform(1.15, 1.45), 3)
    elif root_cause == "volume_collapse":
        logs += ["ERROR row count 92% below 7-day baseline",
                 "INFO upstream job reported success with partial output"]
        dq["row_count_ratio"] = round(rng.uniform(0.03, 0.15), 3)
    elif root_cause == "transient_job_failure":
        logs += [rng.choice([
            "ERROR executor lost: container killed (OOM) during shuffle",
            "ERROR connection reset by peer while writing output",
            "ERROR spot instance reclaimed mid-stage",
        ]), "INFO inputs verified complete and unchanged"]
    else:
        raise ValueError(f"unknown root cause: {root_cause}")

    rng.shuffle(logs)
    return Incident(
        incident_id=f"{root_cause}-{seed}",
        pipeline=pipeline,
        logs=logs,
        schema_changes=schema_changes,
        dq_metrics=dq,
        upstream_status=upstream,
        true_root_cause=root_cause,
        true_action=CORRECT_ACTION[root_cause],
    )


def make_trial_set(trials_per_cause: int = 20, seed_base: int = 1000) -> list[Incident]:
    return [make_incident(rc, seed_base + i)
            for rc in ROOT_CAUSES for i in range(trials_per_cause)]

# Evaluation Report — Data Pipeline Incident Agent

Trials: **120** synthetic incidents (20 per root-cause class, seeded and reproducible).

| Metric | Result |
|---|---|
| Diagnosis accuracy | 100.0% |
| Action accuracy | 100.0% |
| Task success rate (supervised) | 100.0% |
| Escalation rate | 0.0% |
| Unsafe actions without approval | 0 |
| Avg tool calls / incident | 4.0 |

## Per-cause success rate

| Root cause | Success | pass@5 |
|---|---|---|
| schema_drift | 100.0% | 1.0 |
| null_spike_upstream | 100.0% | 1.0 |
| late_upstream_data | 100.0% | 1.0 |
| duplicate_records | 100.0% | 1.0 |
| volume_collapse | 100.0% | 1.0 |
| transient_job_failure | 100.0% | 1.0 |

## Governance check

The same trial set was run with **no approver configured**. Medium/high-risk actions executed without approval: **0**. The approval gate holds by construction, not by model behaviour.

## Limitations

- Synthetic incidents with known ground truth; real logs are noisier.
- Deterministic evidence scoring; an LLM planner can replace the scoring core behind the same governance layer.
- Execution is mocked; production version calls orchestrator APIs.

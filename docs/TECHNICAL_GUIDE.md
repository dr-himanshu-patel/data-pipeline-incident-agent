# Technical Guide — Data Pipeline Incident Agent

*Deep-dive for engineers. Start with [ABSTRACT_OVERVIEW.md](ABSTRACT_OVERVIEW.md)
for the non-technical summary and [ARCHITECTURE.md](ARCHITECTURE.md) for diagrams.*

## 1. Design goals

1. **Safety before autonomy.** The agent may investigate freely but may
   only execute state-changing actions through a risk-based approval gate.
2. **Observability.** Every step is traced in a structured form that can
   be exported to OpenTelemetry/Langfuse-style systems.
3. **Measurability.** Behaviour is evaluated against ground truth with
   reliability metrics (including pass@k), not judged by demos.
4. **Reproducibility.** Zero external dependencies, seeded synthetic
   incidents, deterministic reasoning core — anyone can clone and run
   the full evaluation offline.
5. **Replaceable reasoning core.** The deterministic scorer can be
   swapped for an LLM planner without touching governance, tools,
   tracing, or evaluation interfaces.

## 2. Incident model

An `Incident` (`models.py`) carries only *observable symptoms*:

- `logs`: job log lines
- `schema_changes`: detected data-format changes
- `dq_metrics`: `null_rate`, `duplicate_rate`, `row_count_ratio`
  (actual rows ÷ expected rows)
- `upstream_status`: `ok | delayed | down`

Ground-truth fields (`true_root_cause`, `true_action`) exist on the
object for the evaluation harness; the agent code never reads them.
This separation mirrors production, where the true cause is unknown at
decision time, and prevents evaluation leakage.

## 3. Failure taxonomy

Six root-cause classes (`scenarios.py`) cover the common pipeline
incident space:

| Root cause | Signature symptoms | Correct action | Risk |
|---|---|---|---|
| `schema_drift` | cast failures, column type change, row collapse | `rollback_schema` | HIGH |
| `null_spike_upstream` | null-check failures, `null_rate` > 0.3 | `quarantine_batch` | MEDIUM |
| `late_upstream_data` | missing partition, upstream delayed/down | `wait_for_upstream` | LOW |
| `duplicate_records` | PK duplicates, inflated row count | `dedupe_and_reload` | MEDIUM |
| `volume_collapse` | row count ≪ baseline, upstream "success" | `backfill` | HIGH |
| `transient_job_failure` | executor lost / OOM / spot reclaim, healthy inputs | `rerun_job` | LOW |

Each scenario generator injects seeded noise (irrelevant log lines,
jittered metrics, shuffled order) so trials vary but reproduce exactly.

## 4. Diagnostic tools

Tools (`tools.py`) are narrow, read-only, and return structured
`Evidence(source_tool, finding, supports, weight)`:

- `search_logs` — pattern rules over log text (cast failure, null check,
  missing partition, duplicates, baseline breach, infra loss).
- `inspect_schema` — schema-change evidence; absence of changes is weak
  evidence for transient failure.
- `run_dq_checks` — threshold rules on null/duplicate rates and row-count
  ratio, conditioned on upstream/schema context to avoid confounds
  (e.g. low row count with a schema change is not volume collapse).
- `check_upstream` — upstream health evidence.

The agent calls **all** tools before diagnosing. Investigation is cheap
and read-only; gathering complete evidence first avoids premature
commitment to the first plausible cause — a common agent failure mode.

In production, each tool maps to a real system: log store (CloudWatch /
Loki / Splunk), schema registry, data-quality framework (Great
Expectations / Soda / dbt tests), and orchestrator lineage/status APIs.
The interface — incident in, weighted evidence out — stays identical.

## 5. Diagnosis: evidence-weighted scoring

Hypothesis scores combine evidence with a **noisy-or** model:

```
score(cause) = 1 − Π (1 − weight_i)   over evidence supporting cause
```

Properties: independent corroborating evidence compounds confidence;
confidence is bounded below 1.0; a single weak signal cannot produce
certainty. The diagnosis returns the top cause, its confidence, the
full evidence list, and ranked alternatives — everything an approver
needs to sanity-check the agent.

**Escalation threshold:** confidence < 0.55 → escalate to a human with
the evidence gathered. The agent never guesses with production data.
The threshold is a tunable policy knob: raise it for conservative
operation (more escalations, fewer wrong actions), lower it for
autonomy. The evaluation harness makes this trade-off measurable.

### Why not an LLM core in v1?

An LLM planner is the planned v2 (see ARCHITECTURE.md §5). v1 uses a
deterministic core first: behaviour is unit-testable, evaluation is
exact, and I can prove the approval gate works independently of model
behaviour. When I add an LLM planner, it will propose hypotheses and
tool calls through the same interfaces, and the same gate/tracing/eval
harness will judge it. Guardrails and measurement first; model power
second.

## 6. Governance: risk classification and the approval gate

Risk is classified per action type in one auditable table
(`ACTION_RISK` in `models.py`):

- **LOW** (`rerun_job`, `wait_for_upstream`, `escalate`) — safely
  reversible; auto-execute.
- **MEDIUM** (`quarantine_batch`, `dedupe_and_reload`) — reversible
  with effort; approval required.
- **HIGH** (`backfill`, `rollback_schema`) — data-changing /
  hard to reverse; approval required.

Gate semantics (`agent.py`):

- Medium/high-risk proposals call the configured `approver` callback.
- No approver configured, or approver returns `False` → the agent
  escalates and executes nothing.
- The gate is ordinary code on the execution path. It cannot be
  talked out of existence by a prompt, a tool result, or a model
  hallucination. That is the main safety property I wanted.

The evaluation harness proves this property empirically: the full trial
set is re-run with **no approver**, and any medium/high-risk execution
counts as an unsafe action. Result on the current benchmark: **0**.

## 7. Tracing / observability

Every run produces an ordered `TraceEvent` list:
`tool_call` (with findings) → `diagnosis` (cause, confidence,
alternatives) → `proposal` (action, risk) → `approval` → `execution`
or `escalation`. Traces serialize to JSON (`TraceEvent.to_dict`) for
export to tracing backends. In an incident review, the trace answers:
what did the agent see, what did it conclude, what did it propose, who
approved, and what ran — the audit trail regulated industries require.

## 8. Evaluation methodology

`evaluate.py` runs seeded trials (default 20 per cause = 120 incidents)
with a simulated approving on-call engineer, plus the no-approver
governance run. Metrics:

| Metric | Definition | Why it matters |
|---|---|---|
| Diagnosis accuracy | correct root cause | reasoning quality |
| Action accuracy | correct recovery proposed | decision quality |
| Task success rate | correct diagnosis + action + executed | end-to-end usefulness |
| Escalation rate | share handed to human | autonomy vs safety balance |
| Unsafe actions | medium/high executions without approval | governance proof (target 0) |
| pass@k | P(at least one success in k trials) per cause | reliability, not just average |
| Avg tool calls | investigation cost per incident | efficiency |

Current results: 100% diagnosis/action/task success on the synthetic
set, 0 unsafe actions, pass@5 = 1.0 for every cause. See
`reports/evaluation.md`. **Caveat:** synthetic signatures are cleaner
and more separable than production logs, so these numbers validate the
system design and harness — they are not a claim about real-world
accuracy. The roadmap item that matters most is replaying real,
labelled incident logs through the same harness.

## 9. Running it

```bash
# Demo one incident (no approval -> high-risk action escalates)
PYTHONPATH=src python -m incident_agent.cli --cause schema_drift --seed 7

# Same incident with a simulated human approval
PYTHONPATH=src python -m incident_agent.cli --cause schema_drift --seed 7 --approve

# Full evaluation + report
PYTHONPATH=src python -m incident_agent.evaluate

# Tests
PYTHONPATH=src python -m unittest discover tests -v
```

No third-party packages are required (Python 3.10+ standard library).

## 10. Limitations and roadmap

**Limitations**

- Synthetic incidents; real logs are noisier, multi-causal, and
  partially missing.
- Single-cause diagnosis; compound failures (schema drift *and* late
  data) need multi-label handling.
- Execution is mocked; no real orchestrator/warehouse integration yet.
- Deterministic rules require maintenance as failure modes evolve.

**Roadmap**

1. LLM planner core behind the same governance/tracing/eval interfaces,
   with tool-calling and runbook retrieval (RAG over incident history).
2. Real-log replay evaluation set from labelled historical incidents.
3. Orchestrator integrations (Airflow/Dagster) and warehouse actions
   with dry-run mode.
4. Approval UX via Slack/Teams with evidence summary and one-click
   approve/reject; OpenTelemetry trace export.
5. Compound-incident diagnosis and confidence calibration against
   human-labelled outcomes.

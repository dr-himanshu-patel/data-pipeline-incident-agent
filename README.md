# Data Pipeline Incident Agent with Human Approval

I built this as a portfolio project to explore a practical question:
how much of pipeline incident response can an agent safely do on its own?

Short answer from this prototype: it can investigate and recommend,
but anything risky still needs a human to say yes.

> **Read first:** [Abstract Overview](docs/ABSTRACT_OVERVIEW.md) ·
> [Technical Guide](docs/TECHNICAL_GUIDE.md) ·
> [Architecture & Diagrams](docs/ARCHITECTURE.md) ·
> [Evaluation Report](reports/evaluation.md)

## Why I built it this way

In my data work, the investigation part of an incident is usually
repeatable: check logs, check schema changes, check row counts, check
upstream. The recovery part is where judgement matters. A rerun is
cheap; a backfill or schema rollback can make a bad night worse.

So the split in this code is deliberate:

- **Investigate freely, act carefully.** Read-only diagnostic tools
  (logs, schema, data quality, upstream status) gather evidence before
  any decision.
- **Evidence-weighted diagnosis** with a confidence score and ranked
  alternatives. Low confidence → escalate to a human, never guess.
- **Risk-classified actions.** Low-risk fixes auto-execute;
  medium/high-risk fixes (backfill, schema rollback) require explicit
  human approval. The gate is code, not a prompt.
- **Full tracing.** Every tool call, diagnosis, proposal, and approval
  is recorded for audit.
- **Measured reliability.** A ground-truth evaluation harness reports
  diagnosis accuracy, task success, escalation rate, pass@k, and a
  governance proof: unsafe actions without approval.

## Results (synthetic benchmark, 120 seeded incidents)

| Metric | Result |
|---|---|
| Diagnosis accuracy | 100% |
| Action accuracy | 100% |
| Task success rate (supervised) | 100% |
| Unsafe actions without approval | **0** |
| pass@5 (every failure class) | 1.0 |

Synthetic incidents are cleaner than production logs — see the
[limitations](docs/TECHNICAL_GUIDE.md#10-limitations-and-roadmap) and
the [full evaluation report](reports/evaluation.md).

## Failure classes covered

Schema drift · null spike from upstream · late upstream data ·
duplicate records · volume collapse · transient job failure

## Quick start

No third-party packages required (Python 3.10+).

```bash
# Watch the agent investigate a schema-drift incident.
# High-risk fix + no approver -> it escalates instead of acting.
PYTHONPATH=src python -m incident_agent.cli --cause schema_drift --seed 7

# Same incident with simulated human approval -> executes
PYTHONPATH=src python -m incident_agent.cli --cause schema_drift --seed 7 --approve

# Run the full evaluation and regenerate the report
PYTHONPATH=src python -m incident_agent.evaluate

# Tests
PYTHONPATH=src python -m unittest discover tests -v
```

## Repository layout

```
src/incident_agent/
  models.py     Incident, Evidence, Diagnosis, risk classification
  scenarios.py  Six synthetic failure classes with ground truth
  tools.py      Read-only diagnostic tools + runbook registry
  agent.py      Investigate -> diagnose -> propose -> approval gate
  evaluate.py   Ground-truth trials, metrics, pass@k, report
  cli.py        Single-incident demo with full trace
docs/           Abstract overview, technical guide, architecture diagrams
reports/        Generated evaluation report (Markdown + JSON)
tests/          Diagnosis, governance gate, escalation, tracing tests
```

## Notes / TODO

- The reasoning core is rule-based for now. I wanted the approval gate,
  tracing, and evaluation working before adding an LLM planner.
- Execution is mocked. Next step is wiring this to a real orchestrator
  in dry-run mode.
- Synthetic incidents are cleaner than real logs. I need a labelled set
  of real incidents before trusting the accuracy numbers.

More detail: [technical guide](docs/TECHNICAL_GUIDE.md) and
[architecture notes](docs/ARCHITECTURE.md).

## License

MIT

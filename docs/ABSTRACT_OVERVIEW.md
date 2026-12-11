# Abstract Overview — Data Pipeline Incident Agent

*For hiring managers, product leaders, and non-specialist readers.
Technical detail lives in [TECHNICAL_GUIDE.md](TECHNICAL_GUIDE.md);
diagrams in [ARCHITECTURE.md](ARCHITECTURE.md).*

## The problem in one paragraph

Every organization that runs on data has pipelines — automated jobs that
move and transform data from source systems into reports, dashboards, and
AI models. When a pipeline breaks at 2 a.m., an engineer must read logs,
check whether the data format changed, verify data quality, decide what
went wrong, and choose a fix. Some fixes are harmless (rerun the job).
Others are dangerous (reload historical data, roll back a schema). Doing
the wrong fix can corrupt the very data the business depends on.

## What this project does

The prototype investigates pipeline failures and proposes fixes, but
it is not allowed to perform risky fixes on its own.

1. **Investigate.** The agent checks four evidence sources: job logs,
   schema (data-format) changes, data-quality metrics, and upstream
   system status.
2. **Diagnose.** It weighs the evidence and names the most likely root
   cause with a confidence score — for example, "schema drift, 99%
   confident" or "duplicate records, 94% confident."
3. **Propose.** It selects the recovery action from an engineering
   runbook and classifies its risk: low, medium, or high.
4. **Ask before acting.** Low-risk actions (rerun a job, wait for late
   data) proceed automatically. Medium/high-risk actions (backfill
   history, roll back a schema) **require explicit human approval**.
   Without approval, the agent escalates to the on-call engineer instead
   of acting.
5. **Record everything.** Every tool call, diagnosis, proposal, and
   approval decision is written to a trace, so any incident can be
   audited afterwards.

If the evidence is weak or contradictory, the agent says so and hands
over to a human rather than guessing with production data.

## Why the approval gate matters

For me the interesting question was not whether an agent can act, but
where it should stop. The pattern I ended up with is simple:

- **Guardrails by construction** — the approval gate is code, not a
  prompt the model might ignore.
- **Observability** — full traces of reasoning steps and tool calls.
- **Measured reliability** — an evaluation harness reports diagnosis
  accuracy, task success, escalation rate, and pass@k reliability
  against known ground truth, instead of demo-only claims.
- **Honest uncertainty** — low-confidence cases escalate; limitations
  are documented in the evaluation report.

## Results (synthetic benchmark)

Over 120 seeded synthetic incidents across six failure classes
(schema drift, null spike, late upstream data, duplicates, volume
collapse, transient job failure):

- Diagnosis accuracy: **100%** on this synthetic set
- Correct recovery action proposed: **100%**
- Unsafe actions executed without approval: **0** (verified by running
  the same trials with no approver configured)
- Full report: [../reports/evaluation.md](../reports/evaluation.md)

Synthetic incidents are cleaner than real production logs; the report
states this limitation explicitly and the roadmap includes replaying
real incident logs.

## Who built this and why

I'm Himanshu Patel — PhD in computer vision/ML, instructor in AI &
Data Analytics at Saskatchewan Polytechnic, with a background in
Python/Spark/Kafka data pipelines. This is one of a small set of
portfolio projects I'm building to show how I think about evaluation,
guardrails, and observability in AI systems, not just model calls.

# Data Pipeline Incident Agent with Human Approval

Independent portfolio project by Dr. Himanshu Patel (2026).

## Problem
Data pipeline failures need fast diagnosis, but autonomous recovery actions such as reruns and backfills are risky. This project builds an agent that investigates incidents and proposes fixes, while a human approves any irreversible action.

## Approach
- ReAct-style agent loop over incident logs, schema changes, and data-quality checks
- Tool use: log search, SQL inspection, lineage lookup, runbook retrieval
- Human-in-the-loop approval before rerun/backfill actions
- End-to-end tracing of reasoning steps and tool calls
- Synthetic incident test suite for repeatable evaluation

## Evaluation
- Task success rate and pass@k reliability
- Tool-call accuracy and escalation rate
- Unsafe-action rate (target: zero unapproved actions)
- Mean time to diagnosis

## Planned stack
Python, LangGraph, SQL, DuckDB/PostgreSQL, OpenTelemetry/Langfuse-style tracing, FastAPI, Docker

## Status
In development. This is the flagship project in this portfolio series, combining AI agents with data engineering.

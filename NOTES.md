# Dev notes

## 2026-12-10
- Started with the failure classes I know best from pipeline work:
  schema drift, null spikes, late upstream, duplicates, volume collapse,
  transient job failure.
- Decided against an LLM core for v1. I want the approval gate and the
  evaluation harness proven first; an LLM planner can slot in later
  behind the same interfaces.
- Confidence threshold set to 0.55 for now. It is a guess — needs real
  incident data to tune properly.
- Evaluation on synthetic data is 100%, which mostly tells me the
  signatures are separable. Do not oversell this number.
- TODO: real-log replay set, orchestrator dry-run integration,
  Slack/Teams approval flow, compound incidents (two causes at once).

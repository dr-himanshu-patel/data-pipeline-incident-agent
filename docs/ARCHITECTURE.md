# Architecture — Data Pipeline Incident Agent

Diagrams are written in Mermaid, which GitHub renders natively.

## 1. System block diagram

```mermaid
flowchart TB
    subgraph Sources["Evidence sources (read-only)"]
        LOGS["Job logs"]
        SCHEMA["Schema registry / changes"]
        DQ["Data-quality metrics"]
        UP["Upstream status"]
    end

    subgraph Agent["Incident Agent"]
        TOOLS["Diagnostic tools<br/>search_logs · inspect_schema<br/>run_dq_checks · check_upstream"]
        DIAG["Diagnosis engine<br/>evidence-weighted scoring"]
        PROP["Action proposal<br/>runbook + risk classification"]
        GATE{"Approval gate<br/>risk = medium/high?"}
        EXEC["Executor<br/>(mocked orchestrator API)"]
        ESC["Escalation<br/>to on-call engineer"]
    end

    HUMAN["Human approver<br/>(on-call engineer)"]
    TRACE[("Trace log<br/>every step recorded")]
    EVAL["Evaluation harness<br/>ground-truth trials + metrics"]

    LOGS --> TOOLS
    SCHEMA --> TOOLS
    DQ --> TOOLS
    UP --> TOOLS
    TOOLS --> DIAG --> PROP --> GATE
    GATE -->|"low risk"| EXEC
    GATE -->|"approval granted"| EXEC
    GATE -->|"approval denied / absent"| ESC
    HUMAN -->|"approve / reject"| GATE
    TOOLS -.-> TRACE
    DIAG -.-> TRACE
    PROP -.-> TRACE
    GATE -.-> TRACE
    EXEC -.-> TRACE
    EVAL -->|"seeded incidents"| Agent
```

## 2. Agent decision flowchart

```mermaid
flowchart TD
    A["Incident received"] --> B["Call all read-only diagnostic tools"]
    B --> C["Score root-cause hypotheses<br/>from weighted evidence"]
    C --> D{"Confidence ≥ 0.55?"}
    D -->|"No"| E["Escalate to human<br/>(do not guess)"]
    D -->|"Yes"| F["Select runbook action<br/>+ classify risk"]
    F --> G{"Risk medium or high?"}
    G -->|"No (low)"| H["Execute automatically"]
    G -->|"Yes"| I{"Human approval?"}
    I -->|"Approved"| H
    I -->|"Rejected / no approver"| E
    H --> J["Record trace + outcome"]
    E --> J
```

## 3. Sequence diagram — high-risk incident (schema drift)

```mermaid
sequenceDiagram
    participant P as Pipeline / Alert
    participant A as Incident Agent
    participant T as Diagnostic Tools
    participant H as On-call Engineer
    participant X as Executor

    P->>A: Incident: cast failure, job aborted
    A->>T: search_logs()
    T-->>A: "cast failure" → schema_drift (0.90)
    A->>T: inspect_schema()
    T-->>A: event_ts type changed → schema_drift (0.95)
    A->>T: run_dq_checks()
    T-->>A: no DQ breach
    A->>T: check_upstream()
    T-->>A: upstream healthy
    A->>A: Diagnose schema_drift, confidence 0.995
    A->>A: Propose rollback_schema (HIGH risk)
    A->>H: Approval request + evidence + trace
    H-->>A: Approved
    A->>X: Execute rollback_schema
    X-->>A: Submitted
    A->>A: Write full trace to log
```

## 4. Component map

| Component | File | Responsibility |
|---|---|---|
| Data models | `src/incident_agent/models.py` | Incident, Evidence, Diagnosis, ProposedAction, TraceEvent; risk classification table |
| Scenarios | `src/incident_agent/scenarios.py` | Six synthetic failure classes with ground truth and seeded noise |
| Tools | `src/incident_agent/tools.py` | Read-only diagnostic tools + runbook registry |
| Agent | `src/incident_agent/agent.py` | Investigate → diagnose → propose → approval gate → execute/escalate; tracing |
| Evaluation | `src/incident_agent/evaluate.py` | Ground-truth trials, metrics, pass@k, governance check, report writer |
| CLI demo | `src/incident_agent/cli.py` | Run one incident end to end and print the trace |
| Tests | `tests/test_agent.py` | Diagnosis correctness, approval gate, escalation, trace completeness |

## 5. Production evolution path

```mermaid
flowchart LR
    V1["v1 (this repo)<br/>deterministic scoring<br/>synthetic incidents<br/>mocked execution"]
    V2["v2<br/>LLM planner behind<br/>same governance layer<br/>real log replay"]
    V3["v3<br/>orchestrator APIs<br/>Slack/Teams approvals<br/>OpenTelemetry traces"]
    V1 --> V2 --> V3
```

The governance layer — risk classification, approval gate, tracing,
evaluation — is designed to remain unchanged across all three versions.
Only the reasoning core and the tool/executor integrations evolve.

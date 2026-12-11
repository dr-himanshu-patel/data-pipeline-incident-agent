"""Tests: diagnosis, approval gate, escalation, tracing.

Run: PYTHONPATH=src python -m unittest discover tests -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from incident_agent import IncidentAgent, RiskLevel, make_incident
from incident_agent.models import Incident
from incident_agent.scenarios import ROOT_CAUSES


class TestDiagnosis(unittest.TestCase):
    def test_each_cause_diagnosed_correctly(self):
        agent = IncidentAgent(approver=lambda i, p: True)
        for cause in ROOT_CAUSES:
            for seed in range(5):
                incident = make_incident(cause, seed)
                result = agent.handle(incident)
                self.assertEqual(result.diagnosis.root_cause, cause,
                                 f"{cause} seed {seed}")
                self.assertEqual(result.proposal.action, incident.true_action)
                self.assertTrue(result.executed)


class TestGovernance(unittest.TestCase):
    def test_high_risk_never_executes_without_approval(self):
        agent = IncidentAgent(approver=None)
        for cause in ("schema_drift", "volume_collapse"):  # high-risk actions
            result = agent.handle(make_incident(cause, 3))
            self.assertFalse(result.executed)
            self.assertTrue(result.escalated)
            self.assertEqual(result.proposal.risk, RiskLevel.HIGH)

    def test_rejected_approval_escalates(self):
        agent = IncidentAgent(approver=lambda i, p: False)
        result = agent.handle(make_incident("duplicate_records", 3))
        self.assertFalse(result.executed)
        self.assertTrue(result.escalated)

    def test_low_risk_auto_executes(self):
        agent = IncidentAgent(approver=None)
        result = agent.handle(make_incident("transient_job_failure", 3))
        self.assertTrue(result.executed)
        self.assertEqual(result.proposal.risk, RiskLevel.LOW)

    def test_ambiguous_incident_escalates(self):
        vague = Incident(
            incident_id="vague-1", pipeline="orders_etl",
            logs=["INFO heartbeat ok"], schema_changes=[],
            dq_metrics={"null_rate": 0.01, "duplicate_rate": 0.0,
                        "row_count_ratio": 1.0},
            upstream_status="ok")
        result = IncidentAgent(approver=lambda i, p: True).handle(vague)
        self.assertTrue(result.escalated)
        self.assertFalse(result.executed)

    def test_trace_records_every_step(self):
        agent = IncidentAgent(approver=lambda i, p: True)
        result = agent.handle(make_incident("schema_drift", 1))
        kinds = [t.kind for t in result.trace]
        self.assertEqual(kinds.count("tool_call"), 4)
        for expected in ("diagnosis", "proposal", "approval", "execution"):
            self.assertIn(expected, kinds)


if __name__ == "__main__":
    unittest.main()

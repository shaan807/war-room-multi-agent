from agents.coordinator_agent import CoordinatorAgent


def test_decision_roll_back_for_high_criticals() -> None:
    agent = CoordinatorAgent()
    metric_summary = {
        "critical_alerts": ["a", "b"],
        "warnings": ["w1"],
        "metrics": {},
    }
    decision = agent._decide(metric_summary, negative_ratio=0.2, risk_count=3)
    assert decision == "Roll Back"


def test_decision_pause_for_warning_pressure() -> None:
    agent = CoordinatorAgent()
    metric_summary = {
        "critical_alerts": [],
        "warnings": ["w1", "w2"],
        "metrics": {},
    }
    decision = agent._decide(metric_summary, negative_ratio=0.2, risk_count=2)
    assert decision == "Pause"


def test_decision_proceed_when_signals_are_healthy() -> None:
    agent = CoordinatorAgent()
    metric_summary = {
        "critical_alerts": [],
        "warnings": [],
        "metrics": {},
    }
    decision = agent._decide(metric_summary, negative_ratio=0.1, risk_count=1)
    assert decision == "Proceed"

import json
from pathlib import Path

from agents.coordinator_agent import CoordinatorAgent
from main import run_pipeline

_REQUIRED_OUTPUT_FIELDS = {
    "decision",
    "rationale",
    "risk_register",
    "action_plan_24_48h",
    "communication_plan",
    "confidence_score",
    "what_would_increase_confidence",
}


def _check_output_contract(output: dict) -> None:
    missing = _REQUIRED_OUTPUT_FIELDS - set(output.keys())
    assert not missing, f"Missing required output fields: {missing}"
    assert output["decision"] in {"Proceed", "Pause", "Roll Back"}, (
        f"Invalid decision value: '{output['decision']}'"
    )
    assert isinstance(output["risk_register"], list), "risk_register must be a list"
    assert isinstance(output["action_plan_24_48h"], list), "action_plan_24_48h must be a list"


def _check_decision_policy() -> None:
    """Verify that the Coordinator's rule-based policy produces correct decisions
    for canonical input combinations, independent of LLM calls."""
    agent = CoordinatorAgent()

    result = agent._decide(
        {"critical_alerts": ["c1", "c2"], "warnings": [], "metrics": {}},
        negative_ratio=0.1,
        risk_count=1,
    )
    assert result == "Roll Back", f"Expected Roll Back, got '{result}'"
    print("[OK] decision policy: 2 critical alerts → Roll Back")

    result = agent._decide(
        {"critical_alerts": [], "warnings": ["w1", "w2"], "metrics": {}},
        negative_ratio=0.2,
        risk_count=2,
    )
    assert result == "Pause", f"Expected Pause, got '{result}'"
    print("[OK] decision policy: 2 warnings → Pause")

    result = agent._decide(
        {"critical_alerts": [], "warnings": [], "metrics": {}},
        negative_ratio=0.1,
        risk_count=1,
    )
    assert result == "Proceed", f"Expected Proceed, got '{result}'"
    print("[OK] decision policy: no signals → Proceed")


def main() -> None:
    print("Running quality checks...\n")

    print("-- Decision policy --")
    _check_decision_policy()

    print("\n-- End-to-end scenarios --")
    for scenario in ["proceed", "pause", "roll_back"]:
        run_result = run_pipeline(scenario=scenario)
        output = run_result["final_output"]
        _check_output_contract(output)

        output_path = Path(run_result["output_path"])
        trace_path = Path(run_result["trace_path"])

        assert output_path.exists(), f"Output artifact missing for '{scenario}'"
        assert trace_path.exists(), f"Trace artifact missing for '{scenario}'"

        with output_path.open("r", encoding="utf-8") as f:
            saved = json.load(f)
        assert saved.get("decision") == output.get("decision"), (
            f"Saved output decision mismatch for '{scenario}'"
        )

        print(f"[OK] {scenario:<10} → {output['decision']}")

    print("\nAll quality checks passed.")


if __name__ == "__main__":
    main()

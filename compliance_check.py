import json
from pathlib import Path

from main import run_pipeline


REQUIRED_FILES = [
    "agents/data_analyst_agent.py",
    "agents/marketing_agent.py",
    "agents/pm_agent.py",
    "agents/risk_critic_agent.py",
    "agents/coordinator_agent.py",
    "tools/metric_analysis_tool.py",
    "tools/feedback_analysis_tool.py",
    "tools/release_notes_tool.py",
    "data/release_notes.json",
    "data/metrics.json",
    "data/feedback.json",
]

REQUIRED_OUTPUT_FIELDS = {
    "decision",
    "rationale",
    "risk_register",
    "action_plan_24_48h",
    "communication_plan",
    "confidence_score",
    "what_would_increase_confidence",
}


def _check_required_files(base_dir: Path) -> None:
    for rel in REQUIRED_FILES:
        assert (base_dir / rel).exists(), f"Missing required file: {rel}"
    print(f"  [OK] All {len(REQUIRED_FILES)} required files present")


def _check_input_volume(base_dir: Path) -> None:
    metrics = json.loads((base_dir / "data" / "metrics.json").read_text(encoding="utf-8"))
    feedback = json.loads((base_dir / "data" / "feedback.json").read_text(encoding="utf-8"))

    assert len(metrics.get("metrics", {})) >= 6, "metrics.json must include at least 6 metrics"
    print("  [OK] metrics.json has sufficient metric count")

    assert len(feedback.get("feedback", [])) >= 20, "feedback.json must include at least 20 feedback entries"
    print("  [OK] feedback.json has sufficient feedback entries")


def _check_output_contract() -> None:
    for scenario in ["proceed", "pause", "roll_back"]:
        result = run_pipeline(scenario=scenario)
        output = result["final_output"]

        assert REQUIRED_OUTPUT_FIELDS.issubset(set(output.keys())), f"Output missing fields for {scenario}"
        assert output["decision"] in {"Proceed", "Pause", "Roll Back"}, f"Invalid decision for {scenario}"
        assert isinstance(output["risk_register"], list), f"risk_register type invalid for {scenario}"
        assert isinstance(output["action_plan_24_48h"], list), f"action_plan type invalid for {scenario}"

        output_path = Path(result["output_path"])
        trace_path = Path(result["trace_path"])
        assert output_path.exists(), f"Missing output file for {scenario}"
        assert trace_path.exists(), f"Missing trace file for {scenario}"

        print(f"  [OK] {scenario}: decision={output['decision']}, output+trace files written")


def main() -> None:
    base_dir = Path(__file__).resolve().parent
    print("Running assessment compliance checks...")

    print("\n[1/3] Required files")
    _check_required_files(base_dir)

    print("\n[2/3] Input data volume")
    _check_input_volume(base_dir)

    print("\n[3/3] Output contract (all 3 scenarios)")
    _check_output_contract()

    print("\nAssessment compliance checks passed.")


if __name__ == "__main__":
    main()

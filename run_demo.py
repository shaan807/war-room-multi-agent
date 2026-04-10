import json
from pathlib import Path

from main import run_pipeline


def main() -> None:
    print("Running demo scenarios: proceed, pause, roll_back")

    summary = []
    for scenario in ["proceed", "pause", "roll_back"]:
        result = run_pipeline(scenario=scenario)
        output = result["final_output"]
        summary.append(
            {
                "scenario": scenario,
                "decision": output["decision"],
                "confidence_score": output["confidence_score"],
                "output_path": result["output_path"],
                "trace_path": result["trace_path"],
            }
        )

    print("\n=== Demo Summary ===")
    for row in summary:
        print(
            f"scenario={row['scenario']}, decision={row['decision']}, "
            f"confidence={row['confidence_score']}, output={row['output_path']}"
        )

    summary_path = Path(__file__).resolve().parent / "outputs" / "demo_summary_latest.json"
    with summary_path.open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=True)

    print(f"\nSaved demo summary to: {summary_path}")


if __name__ == "__main__":
    main()
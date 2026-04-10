from main import run_pipeline
from quality_check import _REQUIRED_OUTPUT_FIELDS


def test_pipeline_generates_required_contract_fields() -> None:
    result = run_pipeline()
    output = result["final_output"]

    assert _REQUIRED_OUTPUT_FIELDS.issubset(output.keys())
    assert output["decision"] in {"Proceed", "Pause", "Roll Back"}
    assert isinstance(output["risk_register"], list)
    assert isinstance(output["action_plan_24_48h"], list)

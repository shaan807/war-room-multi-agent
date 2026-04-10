from typing import Any, Dict

from llm import run_llm
from prompt_templates import WAR_ROOM_SYSTEM_PROMPT, build_data_analyst_prompt
from tools.metric_analysis_tool import analyze_metrics


# Business KPI metrics owned by this agent.
# Infrastructure reliability metrics (crash_rate, api_latency_p95, payment_failure_rate)
# are owned by the SRE Agent to maintain a clean separation of concerns.
_BUSINESS_KEYS = {"signup_conversion", "dau", "d7_retention", "support_ticket_volume"}


class DataAnalystAgent:
    name = "Data Analyst Agent"

    def run(self, metrics_payload: Dict[str, Any]) -> Dict[str, Any]:
        all_metrics = metrics_payload.get("metrics", {})
        business_metrics = {k: v for k, v in all_metrics.items() if k in _BUSINESS_KEYS}

        metric_summary = analyze_metrics(business_metrics)

        llm_summary = run_llm(
            build_data_analyst_prompt(metric_summary),
            system_prompt=WAR_ROOM_SYSTEM_PROMPT,
            temperature=0.2,  # analytical — evidence-cited, low variance
        )

        return {
            "metric_summary": metric_summary,
            "analysis_summary": llm_summary,
        }

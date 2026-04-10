from typing import Any, Dict

from config_loader import load_config
from llm import run_llm
from prompt_templates import WAR_ROOM_SYSTEM_PROMPT, build_pm_prompt


PM_CRITERIA = load_config("pm_criteria.json")


class PMAgent:
    name = "PM Agent"

    def run(self, data_insights: Dict[str, Any], marketing_insights: Dict[str, Any]) -> Dict[str, Any]:
        metric_summary = data_insights.get("metric_summary", {})
        feedback_summary = marketing_insights.get("feedback_summary", {})

        pm_summary = run_llm(
            build_pm_prompt(PM_CRITERIA, metric_summary, feedback_summary),
            system_prompt=WAR_ROOM_SYSTEM_PROMPT,
            temperature=0.3,  # structured criteria evaluation — low variance needed
        )

        return {
            "success_criteria": PM_CRITERIA,
            "pm_framing": pm_summary,
        }

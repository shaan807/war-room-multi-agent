from typing import Any, Dict, List

from llm import run_llm
from prompt_templates import WAR_ROOM_SYSTEM_PROMPT, build_marketing_prompt
from tools.feedback_analysis_tool import analyze_feedback


class MarketingAgent:
    name = "Marketing Agent"

    def run(self, feedback_entries: List[str]) -> Dict[str, Any]:
        feedback_summary = analyze_feedback(feedback_entries)
        llm_summary = run_llm(
            build_marketing_prompt(feedback_summary),
            system_prompt=WAR_ROOM_SYSTEM_PROMPT,
            temperature=0.4,  # moderate — empathetic framing but grounded in sentiment data
        )

        return {
            "feedback_summary": feedback_summary,
            "marketing_summary": llm_summary,
        }

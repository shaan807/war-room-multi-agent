import json
import re
from typing import Any, Dict

from llm import run_llm
from prompt_templates import WAR_ROOM_SYSTEM_PROMPT, build_exec_briefing_prompt


_SEVERITY_MAP = {
    "Roll Back": "Critical",
    "Pause": "Elevated",
    "Proceed": "Normal",
}


class ExecBriefingAgent:
    """Generates a C-suite-ready stakeholder brief from the coordinator's final decision.

    Runs after the Coordinator (Group 4) and produces three fields added to final_output:
    - stakeholder_brief  : 3-sentence message ready to send to C-suite / Slack
    - severity_label     : Critical | Elevated | Normal
    - exec_summary       : LLM narrative for the exec briefing document
    """

    name = "Executive Briefing Agent"

    def run(self, coordinator_output: Dict[str, Any]) -> Dict[str, Any]:
        decision = coordinator_output.get("decision", "Pause")
        severity_label = _SEVERITY_MAP.get(decision, "Elevated")

        raw = run_llm(
            build_exec_briefing_prompt(coordinator_output),
            system_prompt=WAR_ROOM_SYSTEM_PROMPT,
            temperature=0.5,  # higher — natural, human-readable language for C-suite comms
        )

        # Try to extract structured JSON from LLM response
        json_match = re.search(r"\{[^{}]+\}", raw, re.DOTALL)
        if json_match:
            try:
                parsed = json.loads(json_match.group())
                stakeholder_brief = str(parsed.get("stakeholder_brief", "")).strip()
                exec_summary = str(parsed.get("exec_summary", "")).strip()
                if stakeholder_brief and exec_summary:
                    return {
                        "stakeholder_brief": stakeholder_brief,
                        "severity_label": severity_label,
                        "exec_summary": exec_summary,
                    }
            except (json.JSONDecodeError, ValueError):
                pass

        # Fallback: treat entire response as exec_summary, derive brief from rationale
        rationale = coordinator_output.get("rationale", "")
        fallback_brief = (
            f"Incident severity: {severity_label}. "
            f"Decision: {decision}. "
            f"{rationale[:180].rstrip('.')}."
        )
        return {
            "stakeholder_brief": fallback_brief,
            "severity_label": severity_label,
            "exec_summary": raw,
        }

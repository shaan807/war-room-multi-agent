from typing import Any, Dict, List

from config_loader import load_config
from llm import run_llm
from prompt_templates import WAR_ROOM_SYSTEM_PROMPT, build_risk_critic_prompt


EVIDENCE_GAPS = load_config("evidence_gaps.json")


class RiskCriticAgent:
    name = "Risk/Critic Agent"

    def run(
        self,
        data_insights: Dict[str, Any],
        marketing_insights: Dict[str, Any],
        release_notes_summary: Dict[str, Any],
    ) -> Dict[str, Any]:
        metric_summary = data_insights.get("metric_summary", {})
        feedback_summary = marketing_insights.get("feedback_summary", {})

        risks: List[Dict[str, str]] = []
        for alert in metric_summary.get("critical_alerts", []):
            risks.append(
                {
                    "risk": alert,
                    "mitigation": "Apply hotfix or rollback and monitor hourly.",
                    "severity": "high",
                }
            )

        for warning in metric_summary.get("warnings", []):
            risks.append(
                {
                    "risk": warning,
                    "mitigation": "Pause expansion and run targeted diagnostics.",
                    "severity": "medium",
                }
            )

        for issue_name, count in feedback_summary.get("top_issues", []):
            if count >= 3:
                risks.append(
                    {
                        "risk": f"Recurring customer issue: {issue_name} ({count} mentions)",
                        "mitigation": "Create focused response squad and customer FAQ update.",
                        "severity": "medium",
                    }
                )

        for known_risk in release_notes_summary.get("known_risks", []):
            risks.append(
                {
                    "risk": f"Pre-identified release risk: {known_risk}",
                    "mitigation": "Track with explicit owner and rollback criteria.",
                    "severity": "medium",
                }
            )

        critique_summary = run_llm(
            build_risk_critic_prompt(metric_summary, feedback_summary, release_notes_summary),
            system_prompt=WAR_ROOM_SYSTEM_PROMPT,
            temperature=0.2,  # adversarial critique — precise, challenge-focused, no softening
        )

        return {
            "risk_register": risks[:8],
            "critique_summary": critique_summary,
            "evidence_gaps": EVIDENCE_GAPS,
        }

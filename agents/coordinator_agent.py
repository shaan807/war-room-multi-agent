import json
import re
from typing import Any, Dict, List

from config_loader import load_config
from llm import run_llm
from prompt_templates import WAR_ROOM_SYSTEM_PROMPT, build_coordinator_validation_prompt


DECISION_POLICY = load_config("decision_policy.json")
ACTION_PLANS = load_config("action_plans.json")
COMMUNICATION_PLAN = load_config("communication_plan.json")


def _merge_metric_summaries(biz: Dict[str, Any], infra: Dict[str, Any]) -> Dict[str, Any]:
    """Combine business (DataAnalyst) and infrastructure (SRE) metric summaries
    into a single unified view for decision policy evaluation."""
    merged: Dict[str, Any] = {"metrics": {}, "warnings": [], "critical_alerts": []}
    merged["metrics"].update(biz.get("metrics", {}))
    merged["metrics"].update(infra.get("metrics", {}))
    merged["warnings"] = biz.get("warnings", []) + infra.get("warnings", [])
    merged["critical_alerts"] = biz.get("critical_alerts", []) + infra.get("critical_alerts", [])
    return merged


class CoordinatorAgent:
    name = "Coordinator Agent"

    def _decide(self, metric_summary: Dict[str, Any], negative_ratio: float, risk_count: int) -> str:
        critical_count = len(metric_summary.get("critical_alerts", []))
        warning_count = len(metric_summary.get("warnings", []))

        rb_policy = DECISION_POLICY["roll_back"]
        pause_policy = DECISION_POLICY["pause"]

        if critical_count >= rb_policy["min_critical_alerts"] or (
            critical_count >= rb_policy["critical_and_negative_ratio"]["critical_alerts"]
            and negative_ratio >= rb_policy["critical_and_negative_ratio"]["negative_ratio"]
        ):
            return "Roll Back"
        if (
            warning_count >= pause_policy["min_warning_alerts"]
            or negative_ratio >= pause_policy["negative_ratio"]
            or risk_count >= pause_policy["min_risk_count"]
        ):
            return "Pause"
        return "Proceed"

    def _confidence(self, metric_summary: Dict[str, Any], negative_ratio: float, infra_health_score: int) -> float:
        conf = DECISION_POLICY["confidence"]
        score = conf["base_score"]
        score -= conf["critical_penalty"] * len(metric_summary.get("critical_alerts", []))
        score -= conf["warning_penalty"] * len(metric_summary.get("warnings", []))
        score -= min(
            conf["negative_ratio_penalty_cap"],
            negative_ratio * conf["negative_ratio_penalty_multiplier"],
        )
        # SRE health factor: healthy infra (+0.02), degraded infra (-0.05)
        if infra_health_score >= 80:
            score += 0.02
        elif infra_health_score < 50:
            score -= 0.05
        return max(conf["min_score"], min(conf["max_score"], round(score, 2)))

    def _build_action_plan(self, decision: str) -> List[Dict[str, str]]:
        return ACTION_PLANS.get(decision, ACTION_PLANS["Pause"])

    def _llm_validate(
        self,
        decision: str,
        confidence: float,
        agent_summaries: Dict[str, Any],
        metric_summary: Dict[str, Any],
        negative_ratio: float,
    ) -> Dict[str, Any]:
        """Call LLM for validation; parse JSON response to extract confidence adjustment."""
        prompt = build_coordinator_validation_prompt(
            decision=decision,
            confidence=confidence,
            agent_summaries=agent_summaries,
            critical_alerts=metric_summary.get("critical_alerts", []),
            warnings=metric_summary.get("warnings", []),
            negative_ratio=negative_ratio,
        )
        raw = run_llm(prompt, system_prompt=WAR_ROOM_SYSTEM_PROMPT, temperature=0.1)  # strict JSON output

        json_match = re.search(r"\{[^{}]+\}", raw, re.DOTALL)
        if json_match:
            try:
                parsed = json.loads(json_match.group())
                adjustment = float(parsed.get("confidence_adjustment", 0.0))
                adjustment = max(-0.1, min(0.1, adjustment))
                return {
                    "verdict": "agrees" if parsed.get("agrees", True) else "disagrees",
                    "adjustment": round(adjustment, 3),
                    "reasoning": str(parsed.get("key_reasoning", "")),
                }
            except (json.JSONDecodeError, ValueError):
                pass

        return {"verdict": "unverified", "adjustment": 0.0, "reasoning": raw[:200]}

    def run(
        self,
        data_output: Dict[str, Any],
        marketing_output: Dict[str, Any],
        pm_output: Dict[str, Any],
        risk_output: Dict[str, Any],
        sre_output: Dict[str, Any],
    ) -> Dict[str, Any]:
        # Merge business (DataAnalyst) + infra (SRE) metric summaries for unified decision logic
        biz_metric_summary = data_output.get("metric_summary", {})
        infra_metric_summary = sre_output.get("infra_metric_summary", {})
        metric_summary = _merge_metric_summaries(biz_metric_summary, infra_metric_summary)

        feedback_summary = marketing_output.get("feedback_summary", {})
        negative_ratio = feedback_summary.get("negative_ratio", 0.0)
        infra_health_score = sre_output.get("infra_health_score", 100)

        risk_register = risk_output.get("risk_register", [])
        decision = self._decide(metric_summary, negative_ratio, len(risk_register))
        base_confidence = self._confidence(metric_summary, negative_ratio, infra_health_score)

        key_metric_refs = [
            f"{name}: latest={detail['latest_value']}, delta={detail['absolute_delta']}"
            for name, detail in metric_summary.get("metrics", {}).items()
        ]

        agent_summaries = {
            "data": data_output.get("analysis_summary", ""),
            "sre": sre_output.get("sre_summary", ""),
            "marketing": marketing_output.get("marketing_summary", ""),
            "pm": pm_output.get("pm_framing", ""),
            "risk": risk_output.get("critique_summary", ""),
        }

        # LLM validation — materially adjusts confidence and enriches rationale
        llm_validation = self._llm_validate(
            decision, base_confidence, agent_summaries, metric_summary, negative_ratio
        )
        conf = DECISION_POLICY["confidence"]
        final_confidence = max(
            conf["min_score"],
            min(conf["max_score"], round(base_confidence + llm_validation["adjustment"], 3)),
        )

        rationale = (
            f"Decision={decision}. Critical alerts={len(metric_summary.get('critical_alerts', []))}, "
            f"warnings={len(metric_summary.get('warnings', []))}, negative_feedback_ratio={negative_ratio}. "
            f"Infra health={infra_health_score}/100, error_budget_burn={sre_output.get('error_budget_burn_rate', 0.0)}. "
            f"Metric references: {'; '.join(key_metric_refs[:6])}. "
            f"LLM validation ({llm_validation['verdict']}): {llm_validation['reasoning']}"
        )

        return {
            "decision": decision,
            "rationale": rationale,
            "risk_register": risk_register,
            "action_plan_24_48h": self._build_action_plan(decision),
            "communication_plan": COMMUNICATION_PLAN,
            "confidence_score": final_confidence,
            "what_would_increase_confidence": risk_output.get("evidence_gaps", []),
            "llm_validation": llm_validation,
            "agent_summaries": agent_summaries,
            "sre_snapshot": {
                "infra_health_score": infra_health_score,
                "error_budget_burn_rate": sre_output.get("error_budget_burn_rate", 0.0),
            },
        }

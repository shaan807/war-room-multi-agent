from typing import Any, Dict

from llm import run_llm
from prompt_templates import WAR_ROOM_SYSTEM_PROMPT, build_sre_prompt
from tools.metric_analysis_tool import analyze_metrics


# Infra-owned metrics — reliability, latency, and payment health
_INFRA_KEYS = {"crash_rate", "api_latency_p95", "payment_failure_rate"}

# SLO hard limits used for error-budget burn-rate (matches metric_thresholds.json critical values)
_SLO_CRITICAL = {
    "crash_rate": 0.12,
    "api_latency_p95": 1100.0,
    "payment_failure_rate": 0.08,
}


def _error_budget_burn_rate(infra_metric_summary: Dict[str, Any]) -> float:
    """Fraction of error budget consumed: >1.0 means SLO already breached."""
    metrics = infra_metric_summary.get("metrics", {})
    burns = []
    for key, threshold in _SLO_CRITICAL.items():
        if key in metrics:
            latest = metrics[key]["latest_value"]
            burns.append(min(latest / threshold, 2.0))  # cap at 2x to avoid runaway
    return round(sum(burns) / len(burns), 3) if burns else 0.0


def _infra_health_score(infra_metric_summary: Dict[str, Any], burn_rate: float) -> int:
    """0–100 score. 100 = fully healthy; 0 = catastrophic infra failure."""
    critical = len(infra_metric_summary.get("critical_alerts", []))
    warnings = len(infra_metric_summary.get("warnings", []))
    # Deduct for SLO breaches and error-budget over-burn
    over_burn_penalty = max(0, int((burn_rate - 1.0) * 25))
    score = 100 - (critical * 25) - (warnings * 12) - over_burn_penalty
    return max(0, min(100, score))


class SREAgent:
    name = "SRE Agent"

    def run(self, metrics_payload: Dict[str, Any]) -> Dict[str, Any]:
        all_metrics = metrics_payload.get("metrics", {})
        infra_metrics = {k: v for k, v in all_metrics.items() if k in _INFRA_KEYS}

        infra_metric_summary = analyze_metrics(infra_metrics)
        burn_rate = _error_budget_burn_rate(infra_metric_summary)
        health_score = _infra_health_score(infra_metric_summary, burn_rate)

        sre_summary = run_llm(
            build_sre_prompt(infra_metric_summary, burn_rate, health_score),
            system_prompt=WAR_ROOM_SYSTEM_PROMPT,
            temperature=0.1,  # precise SLO/technical analysis — minimal creativity
        )

        return {
            "infra_metric_summary": infra_metric_summary,
            "error_budget_burn_rate": burn_rate,
            "infra_health_score": health_score,
            "sre_summary": sre_summary,
        }

from typing import Any, Dict, List

from config_loader import load_config

CRITICAL_METRICS = load_config("metric_thresholds.json")


def _trend(first: float, last: float) -> str:
    if last > first:
        return "increasing"
    if last < first:
        return "decreasing"
    return "flat"


def analyze_metrics(metrics: Dict[str, List[float]]) -> Dict[str, Any]:
    summary: Dict[str, Any] = {"metrics": {}, "warnings": [], "critical_alerts": []}

    for name, values in metrics.items():
        if not values:
            continue

        first = float(values[0])
        last = float(values[-1])
        delta = last - first
        pct_delta = (delta / first) if first != 0 else 0.0
        metric_info = {
            "first_value": round(first, 4),
            "latest_value": round(last, 4),
            "trend": _trend(first, last),
            "absolute_delta": round(delta, 4),
            "pct_delta": round(pct_delta, 4),
        }
        summary["metrics"][name] = metric_info

        if name in CRITICAL_METRICS:
            rule = CRITICAL_METRICS[name]
            direction = rule["direction"]
            if direction == "lower_is_better":
                if last >= rule["critical"]:
                    summary["critical_alerts"].append(
                        f"{name} critical at {last:.4f} (threshold {rule['critical']:.4f})"
                    )
                elif last >= rule["warning"]:
                    summary["warnings"].append(
                        f"{name} warning at {last:.4f} (threshold {rule['warning']:.4f})"
                    )
            else:
                if pct_delta <= rule["critical"]:
                    summary["critical_alerts"].append(
                        f"{name} critical drop {pct_delta:.2%} (threshold {rule['critical']:.2%})"
                    )
                elif pct_delta <= rule["warning"]:
                    summary["warnings"].append(
                        f"{name} warning drop {pct_delta:.2%} (threshold {rule['warning']:.2%})"
                    )

    return summary

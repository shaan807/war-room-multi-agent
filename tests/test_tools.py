from tools.feedback_analysis_tool import analyze_feedback
from tools.metric_analysis_tool import analyze_metrics


def test_metric_analysis_detects_alerts() -> None:
    metrics = {
        "crash_rate": [0.03, 0.05, 0.09],
        "api_latency_p95": [700, 850, 1150],
        "payment_failure_rate": [0.02, 0.03, 0.06],
        "d7_retention": [0.4, 0.35, 0.3],
    }
    result = analyze_metrics(metrics)

    assert len(result["critical_alerts"]) >= 1
    assert len(result["warnings"]) >= 1


def test_feedback_analysis_counts_sentiment_and_issues() -> None:
    feedback = [
        "Great feature, very smooth.",
        "Checkout failed and app is slow.",
        "Confusing settings and error popup.",
    ]
    result = analyze_feedback(feedback)

    assert result["sentiment_counts"]["positive"] >= 1
    assert result["sentiment_counts"]["negative"] >= 1
    assert len(result["top_issues"]) >= 1

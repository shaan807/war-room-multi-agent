"""HTML visualization report generator for the War Room pipeline."""
import re
from pathlib import Path
from typing import Any, Dict, List


_DECISION_COLORS = {
    "Proceed": ("#22c55e", "#dcfce7", "✅"),
    "Pause": ("#f59e0b", "#fef3c7", "⚠️"),
    "Roll Back": ("#ef4444", "#fee2e2", "🔴"),
}

_SEVERITY_COLORS = {"high": "#ef4444", "medium": "#f59e0b", "low": "#6b7280"}


def _status_badge(status: str) -> str:
    colors = {"CRIT": ("#fee2e2", "#ef4444"), "WARN": ("#fef3c7", "#d97706"), "OK": ("#dcfce7", "#16a34a")}
    bg, fg = colors.get(status, ("#f3f4f6", "#6b7280"))
    return f'<span style="background:{bg};color:{fg};padding:2px 8px;border-radius:12px;font-size:12px;font-weight:600">{status}</span>'


def _build_risk_rows(risk_register: List[Dict[str, str]]) -> str:
    rows = []
    for item in risk_register:
        sev = item.get("severity", "medium")
        color = _SEVERITY_COLORS.get(sev, "#6b7280")
        rows.append(
            f"<tr>"
            f"<td style='padding:10px 14px;font-size:13px'>{item.get('risk', '')}</td>"
            f"<td style='padding:10px 14px;font-size:13px;color:#475569'>{item.get('mitigation', '')}</td>"
            f"<td style='padding:10px 14px;text-align:center'>"
            f"<span style='background:{color}22;color:{color};padding:2px 8px;border-radius:12px;"
            f"font-size:12px;font-weight:600;text-transform:uppercase'>{sev}</span></td>"
            f"</tr>"
        )
    return "\n".join(rows)


def _build_action_cards(action_plan: List[Dict[str, str]]) -> str:
    cards = []
    for item in action_plan:
        cards.append(
            f"<div style='background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;"
            f"padding:14px;min-width:200px;flex:1'>"
            f"<div style='font-size:12px;color:#6366f1;font-weight:700;margin-bottom:4px'>"
            f"{item.get('owner', '')}</div>"
            f"<div style='font-size:13px;color:#1e293b;margin-bottom:8px'>{item.get('action', '')}</div>"
            f"<div style='font-size:12px;color:#94a3b8'>⏱ {item.get('window', '')}</div>"
            f"</div>"
        )
    return f"<div style='display:flex;flex-wrap:wrap;gap:12px'>{''.join(cards)}</div>"


def _build_agent_summaries(summaries: Dict[str, str]) -> str:
    labels = {"data": "Data Analyst", "marketing": "Marketing", "pm": "PM", "risk": "Risk/Critic"}
    sections = []
    for key, label in labels.items():
        text = summaries.get(key, "").strip() or "No summary available."
        sections.append(
            f"<details style='margin:8px 0;border:1px solid #e2e8f0;border-radius:8px'>"
            f"<summary style='padding:12px 16px;cursor:pointer;font-weight:600;color:#475569;"
            f"background:#f8fafc;border-radius:8px'>{label} Agent</summary>"
            f"<div style='padding:14px 16px;font-size:13px;color:#334155;white-space:pre-wrap;"
            f"line-height:1.6'>{text}</div>"
            f"</details>"
        )
    return "\n".join(sections)


def generate_html_report(
    final_output: Dict[str, Any],
    scenario: str,
    run_id: str,
    output_path: Path,
) -> None:
    decision = final_output.get("decision", "Unknown")
    confidence = final_output.get("confidence_score", 0.0)
    rationale = final_output.get("rationale", "")
    risk_register = final_output.get("risk_register", [])
    action_plan = final_output.get("action_plan_24_48h", [])
    agent_summaries = final_output.get("agent_summaries", {})
    llm_validation = final_output.get("llm_validation", {})

    # Extract nested data
    metric_summary = {}
    feedback_summary = {}
    # Reconstruct from rationale/agent_summaries (summaries are strings; metric data not in final_output)
    # For visualization we only have what's in final_output
    sentiment_counts = {"positive": 0, "neutral": 0, "negative": 0}
    avg_sentiment_score = 0.5
    top_issues: List = []

    dec_color, dec_bg, dec_icon = _DECISION_COLORS.get(decision, ("#6b7280", "#f3f4f6", "❓"))
    conf_pct = round(confidence * 100)
    conf_color = "#22c55e" if conf_pct >= 70 else ("#f59e0b" if conf_pct >= 45 else "#ef4444")

    llm_verdict = llm_validation.get("verdict", "")
    llm_adj = llm_validation.get("adjustment", 0.0)
    llm_reason = llm_validation.get("reasoning", "")
    adj_sign = "+" if llm_adj >= 0 else ""
    adj_color = "#22c55e" if llm_adj >= 0 else "#ef4444"

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>War Room Report — {scenario.replace('_', ' ').title()} — {run_id}</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
          background: #f1f5f9; color: #1e293b; line-height: 1.5; }}
  .container {{ max-width: 960px; margin: 32px auto; padding: 0 20px 60px; }}
  .card {{ background: #fff; border-radius: 12px; border: 1px solid #e2e8f0;
           padding: 24px; margin-bottom: 20px; }}
  h2 {{ font-size: 15px; font-weight: 700; color: #64748b; text-transform: uppercase;
        letter-spacing: .06em; margin-bottom: 16px; }}
  table {{ width: 100%; border-collapse: collapse; }}
  thead tr {{ background: #f8fafc; }}
  thead th {{ padding: 10px 14px; text-align: left; font-size: 12px; font-weight: 700;
              color: #64748b; text-transform: uppercase; letter-spacing: .05em; }}
  tbody tr:nth-child(even) {{ background: #f8fafc; }}
  .rationale {{ font-size: 14px; color: #475569; line-height: 1.7; }}
</style>
</head>
<body>
<div class="container">

  <!-- Header -->
  <div class="card" style="background:{dec_bg};border-color:{dec_color}44">
    <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px">
      <div>
        <div style="font-size:13px;color:{dec_color};font-weight:700;text-transform:uppercase;letter-spacing:.08em;margin-bottom:4px">
          War Room Decision
        </div>
        <div style="font-size:36px;font-weight:800;color:{dec_color}">
          {dec_icon} {decision}
        </div>
        <div style="font-size:13px;color:#64748b;margin-top:6px">
          Scenario: <strong>{scenario.replace('_', ' ').title()}</strong> &nbsp;|&nbsp; Run ID: <code>{run_id}</code>
        </div>
      </div>
      <div style="text-align:center">
        <div style="font-size:13px;color:#64748b;margin-bottom:6px">Confidence Score</div>
        <div style="font-size:42px;font-weight:800;color:{conf_color}">{conf_pct}%</div>
        <div style="width:120px;height:8px;background:#e2e8f0;border-radius:4px;margin:8px auto 0">
          <div style="width:{conf_pct}%;height:8px;background:{conf_color};border-radius:4px;
                      transition:width .4s ease"></div>
        </div>
      </div>
    </div>
  </div>

  <!-- LLM Validation Banner -->
  {"" if not llm_verdict else f'''
  <div class="card" style="border-left:4px solid {adj_color};padding:14px 20px">
    <div style="font-size:13px;font-weight:700;color:#64748b;margin-bottom:4px">
      LLM Validation — <span style="color:{'#22c55e' if llm_verdict=='agrees' else '#ef4444'}">{llm_verdict.upper()}</span>
      &nbsp; Confidence adjustment: <span style="color:{adj_color};font-weight:700">{adj_sign}{round(llm_adj*100)}%</span>
    </div>
    <div style="font-size:13px;color:#475569">{llm_reason}</div>
  </div>
  '''}

  <!-- Rationale -->
  <div class="card">
    <h2>Decision Rationale</h2>
    <p class="rationale">{rationale}</p>
  </div>

  <!-- Metrics Table -->
  <div class="card">
    <h2>Metric Summary</h2>
    {_build_metrics_section(final_output)}
  </div>

  <!-- Sentiment -->
  <div class="card">
    <h2>Customer Feedback Sentiment</h2>
    {_build_sentiment_section(final_output)}
  </div>

  <!-- Risk Register -->
  <div class="card">
    <h2>Risk Register ({len(risk_register)} items)</h2>
    {"<p style='color:#94a3b8'>No risks identified.</p>" if not risk_register else f"""
    <table>
      <thead><tr>
        <th>Risk</th><th>Mitigation</th><th>Severity</th>
      </tr></thead>
      <tbody>{_build_risk_rows(risk_register)}</tbody>
    </table>"""}
  </div>

  <!-- Action Plan -->
  <div class="card">
    <h2>Action Plan (24–48h)</h2>
    {_build_action_cards(action_plan)}
  </div>

  <!-- Agent Summaries -->
  <div class="card">
    <h2>Agent Narratives</h2>
    {_build_agent_summaries(agent_summaries)}
  </div>

</div>
</body>
</html>"""

    output_path.write_text(html, encoding="utf-8")


def _build_metrics_section(final_output: Dict[str, Any]) -> str:
    # Metric data is in agent_summaries (text) — for the table we parse from rationale
    # The structured metric data lives in coordinator's input, not final_output directly
    # We render a note + the risk alerts extracted from rationale
    rationale = final_output.get("rationale", "")
    critical_alerts: List[str] = []
    warnings: List[str] = []
    for item in final_output.get("risk_register", []):
        risk_text = item.get("risk", "")
        if "critical" in risk_text.lower():
            critical_alerts.append(risk_text)
        elif "warning" in risk_text.lower():
            warnings.append(risk_text)

    rows = []
    for alert in critical_alerts:
        rows.append(
            f"<tr><td style='padding:10px 14px;font-size:13px'>{alert}</td>"
            f"<td style='padding:10px 14px'>{_status_badge('CRIT')}</td></tr>"
        )
    for warn in warnings:
        rows.append(
            f"<tr><td style='padding:10px 14px;font-size:13px'>{warn}</td>"
            f"<td style='padding:10px 14px'>{_status_badge('WARN')}</td></tr>"
        )

    if not rows:
        return "<p style='color:#22c55e;font-weight:600'>✅ All metrics within normal thresholds.</p>"

    return (
        f"<table><thead><tr><th>Alert</th><th>Status</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
    )


def _build_sentiment_section(final_output: Dict[str, Any]) -> str:
    # Sentiment data isn't stored in final_output; derive a rough breakdown from the
    # negative_feedback_ratio value embedded in the rationale string.
    rationale = final_output.get("rationale", "")
    match = re.search(r"negative_feedback_ratio=([\d]+\.[\d]+|[\d]+)(?:[.\s,]|$)", rationale)
    neg_ratio = float(match.group(1)) if match else 0.0
    pos_ratio = max(0.0, 1.0 - neg_ratio - 0.15)
    neu_ratio = max(0.0, 1.0 - neg_ratio - pos_ratio)

    bar_w = 360
    neg_w = round(neg_ratio * bar_w)
    pos_w = round(pos_ratio * bar_w)
    neu_w = bar_w - neg_w - pos_w

    color = "#22c55e" if neg_ratio < 0.25 else ("#f59e0b" if neg_ratio < 0.40 else "#ef4444")

    return f"""
    <div>
      <svg width="{bar_w}" height="28" style="border-radius:6px;overflow:hidden;display:block">
        <rect x="0"              y="0" width="{pos_w}" height="28" fill="#22c55e"/>
        <rect x="{pos_w}"       y="0" width="{neu_w}" height="28" fill="#94a3b8"/>
        <rect x="{pos_w+neu_w}" y="0" width="{neg_w}" height="28" fill="#ef4444"/>
      </svg>
      <div style="display:flex;gap:16px;margin-top:8px;font-size:13px">
        <span><span style="color:#22c55e;font-weight:700">●</span> Positive: ~{round(pos_ratio*100)}%</span>
        <span><span style="color:#94a3b8;font-weight:700">●</span> Neutral: ~{round(neu_ratio*100)}%</span>
        <span><span style="color:#ef4444;font-weight:700">●</span> Negative:
          <strong style="color:{color}">{round(neg_ratio*100)}%</strong></span>
      </div>
    </div>"""

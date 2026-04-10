from typing import Any, Dict


WAR_ROOM_SYSTEM_PROMPT = (
    "You are a senior launch war-room analyst. "
    "Be precise, evidence-first, and concise. "
    "Do not invent data. Use only provided inputs."
)


def build_data_analyst_prompt(metric_summary: Dict[str, Any]) -> str:
    return (
        "You are a Business Intelligence Analyst embedded in a product launch war room.\n"
        "Your job is to interpret business KPI signals and translate raw numbers into "
        "a clear readiness narrative for the Coordinator.\n\n"
        "Scope: signup_conversion, DAU, d7_retention, support_ticket_volume ONLY.\n"
        "Do NOT comment on infrastructure metrics (crash rate, latency, payment failures) "
        "— those are owned by the SRE Agent.\n\n"
        "Output format (use these exact section headers):\n"
        "## Business Signal Summary\n"
        "- [3 bullets, each must cite the metric name + latest value + direction, e.g. "
        "'d7_retention at 0.27 (-18% from baseline), declining 7 consecutive days']\n\n"
        "## Most Concerning Metric\n"
        "- [1-2 bullets: the single biggest business risk, with % change and absolute value]\n\n"
        "## Coordinator Input\n"
        "[1 paragraph, max 3 sentences: business-only go/no-go signal. "
        "State whether business KPIs support or contradict proceeding. "
        "Be direct — no hedging.]\n\n"
        "Hard constraints:\n"
        "- Every claim must cite a specific number from the data below\n"
        "- Do not soften findings — if a metric is in freefall, say so explicitly\n"
        "- Do not speculate on causes; report what the numbers show\n\n"
        f"Business Metric Findings:\n{metric_summary}"
    )


def build_sre_prompt(
    infra_metric_summary: Dict[str, Any],
    burn_rate: float,
    health_score: int,
) -> str:
    verdict = (
        "CRITICAL" if health_score < 50
        else "DEGRADED" if health_score < 80
        else "SAFE"
    )
    return (
        "You are a Site Reliability Engineer (SRE) in a product launch war room.\n"
        "Your job is to give an unambiguous infrastructure health verdict and flag any SLO violations "
        "that would block or endanger a production release.\n\n"
        "Scope: crash_rate, api_latency_p95, payment_failure_rate ONLY.\n"
        "Do NOT comment on business growth metrics — those are owned by the Data Analyst.\n\n"
        f"Computed Infrastructure Verdict: {verdict} (health score {health_score}/100)\n\n"
        "Output format (use these exact section headers):\n"
        "## Infrastructure Verdict\n"
        f"[Start with: 'Infrastructure status: {verdict}.' Then 1 sentence explaining why.]\n\n"
        "## SLO Status\n"
        "- [1 bullet per metric: state exact current value, SLO threshold, and whether breached. "
        "Example: 'crash_rate: 0.119 — BREACHED (SLO threshold 0.12, current burn rate 0.99x)']\n\n"
        "## Error Budget Assessment\n"
        "[1-2 sentences: is the error budget depleted, at risk, or healthy? "
        f"Current burn rate is {burn_rate}x (>1.0 = SLO already breached). Be explicit.]\n\n"
        "## Release Recommendation\n"
        "[1 sentence only: Safe to Proceed / Pause for investigation / Immediate Rollback Required. "
        "State the single biggest infra risk driving this recommendation.]\n\n"
        "Hard constraints:\n"
        "- Cite exact metric values from the data — no approximations\n"
        "- Do not speculate on root cause; report observed values vs thresholds\n"
        "- If any SLO is breached, state it explicitly — do not downplay\n\n"
        f"Infra Metric Findings:\n{infra_metric_summary}\n\n"
        f"Error Budget Burn Rate: {burn_rate} (>1.0 = SLO breached)\n"
        f"Infra Health Score: {health_score}/100"
    )


def build_marketing_prompt(feedback_summary: Dict[str, Any]) -> str:
    return (
        "You are a Customer Communications Strategist in a product launch war room.\n"
        "Your job is to interpret user sentiment signals and advise on internal and external "
        "communication strategy based on what customers are actually saying.\n\n"
        "Output format (use these exact section headers):\n"
        "## Sentiment Readout\n"
        "- [2 bullets: overall sentiment score and dominant emotion, each citing exact counts or ratios "
        "from the data — e.g. 'Negative sentiment at 38% (avg score 0.31/1.0), driven by stability complaints']\n\n"
        "## Recurring Customer Frictions\n"
        "- [Max 4 bullets: top issues by mention count. Each bullet: issue name + count + "
        "1-sentence description of the user pain expressed]\n\n"
        "## Messaging Guidance\n"
        "Internal (2 bullets): What engineering/ops teams need to know about user impact right now.\n"
        "External (2 bullets): What to communicate to users — specific tone and key message per bullet.\n\n"
        "Hard constraints:\n"
        "- Ground every sentiment claim in counts or ratios from the data — no vague adjectives\n"
        "- Do not suggest messages that contradict the sentiment data (e.g. don't say 'users are happy' "
        "if negative ratio is >30%)\n"
        "- Be specific about which user segments are affected if the data supports it\n\n"
        f"Feedback Summary:\n{feedback_summary}"
    )


def build_pm_prompt(criteria: Dict[str, str], metric_summary: Dict[str, Any], feedback_summary: Dict[str, Any]) -> str:
    return (
        "You are a Product Manager running the launch governance review in a war room.\n"
        "Your job is to evaluate each success criterion against current evidence and deliver "
        "a clear go/no-go position to the Coordinator.\n\n"
        "Output format (use these exact section headers):\n"
        "## Criteria Status\n"
        "[Table-style or bullet list — one row per criterion: "
        "criterion name | status (MET / AT RISK / FAILED) | evidence (specific number or quote)]\n\n"
        "## User Impact Assessment\n"
        "[1 paragraph, max 4 sentences: who is affected, how severely, and what the user experience "
        "looks like right now. Cite specific metrics or feedback themes.]\n\n"
        "## PM Position\n"
        "[State one of: PROCEED / PAUSE / ROLL BACK — then give 2-3 sentences of rationale. "
        "This is your input to the Coordinator, not the final decision. "
        "Be direct about your position and what would change it.]\n\n"
        "Hard constraints:\n"
        "- Every criterion status must map to specific evidence from the inputs\n"
        "- If evidence is missing for a criterion, mark it as 'INSUFFICIENT DATA'\n"
        "- Do not mark a criterion as MET if any supporting metric shows a negative trend\n\n"
        f"Success Criteria:\n{criteria}\n\n"
        f"Metric Summary:\n{metric_summary}\n\n"
        f"Feedback Summary:\n{feedback_summary}"
    )


def build_coordinator_validation_prompt(
    decision: str,
    confidence: float,
    agent_summaries: Dict[str, Any],
    critical_alerts: list,
    warnings: list,
    negative_ratio: float,
) -> str:
    return (
        "Task: Validate the deterministic launch decision and return a structured JSON object only.\n"
        "Based on the agent narratives and evidence, determine if the decision is correct "
        "and whether confidence should be adjusted.\n\n"
        "Return ONLY valid JSON matching this exact schema (no markdown, no prose outside JSON):\n"
        '{"agrees": <true|false>, "confidence_adjustment": <float between -0.1 and 0.1>, '
        '"key_reasoning": "<one concise sentence>"}\n\n'
        "Rules for confidence_adjustment:\n"
        "- Use +0.05 to +0.10 if all agents are strongly aligned with the decision\n"
        "- Use -0.05 to -0.10 if agents surface contradicting signals or the decision seems too cautious/aggressive\n"
        "- Use 0.0 if evidence is ambiguous or mixed\n\n"
        f"Proposed Decision: {decision}\n"
        f"Deterministic Confidence: {confidence}\n"
        f"Critical Alerts ({len(critical_alerts)}): {critical_alerts}\n"
        f"Warnings ({len(warnings)}): {warnings}\n"
        f"Negative Feedback Ratio: {negative_ratio}\n\n"
        f"Data Analyst Summary:\n{agent_summaries.get('data', 'N/A')}\n\n"
        f"SRE Summary:\n{agent_summaries.get('sre', 'N/A')}\n\n"
        f"Marketing Summary:\n{agent_summaries.get('marketing', 'N/A')}\n\n"
        f"PM Framing:\n{agent_summaries.get('pm', 'N/A')}\n\n"
        f"Risk Critique:\n{agent_summaries.get('risk', 'N/A')}"
    )


def build_risk_critic_prompt(
    metric_summary: Dict[str, Any],
    feedback_summary: Dict[str, Any],
    release_notes_summary: Dict[str, Any],
) -> str:
    return (
        "You are a Red Team Analyst in a product launch war room.\n"
        "Your job is NOT to confirm what the other agents found — it is to actively challenge "
        "assumptions, find what is being overlooked, and surface risks that optimism bias might hide.\n"
        "Assume the other agents are being too kind to the data. Your job is to be the voice "
        "that stops the team from making a mistake they will regret.\n\n"
        "Output format (use these exact section headers):\n"
        "## Weak Assumptions Being Made\n"
        "- [Max 4 bullets: each names a specific assumption the team appears to be making "
        "and explains why it may be wrong. Must be grounded in the input data.]\n\n"
        "## Critical Evidence Gaps\n"
        "- [Max 5 bullets: data that is missing, ambiguous, or too short a window to trust. "
        "For each gap, state what decision-relevant question it leaves unanswered.]\n\n"
        "## Risks Being Underweighted\n"
        "- [Max 3 bullets: risks in the data that appear in warnings or feedback but may not "
        "be getting enough attention. Each bullet: risk + why it could escalate.]\n\n"
        "## Safety Checks Required (Next 24h)\n"
        "- [Max 5 bullets: specific, actionable monitoring checks or validation steps that must "
        "happen before declaring the situation resolved. Be concrete — name metrics and thresholds.]\n\n"
        "Hard constraints:\n"
        "- You MUST challenge at least one finding that looks safe or positive — explain why it "
        "might be a false signal\n"
        "- Do not repeat risk register items already raised — find what was missed\n"
        "- Do not hedge with 'may potentially possibly' — state risks directly\n\n"
        f"Metric Summary:\n{metric_summary}\n\n"
        f"Feedback Summary:\n{feedback_summary}\n\n"
        f"Release Notes Summary:\n{release_notes_summary}"
    )


def build_exec_briefing_prompt(coordinator_output: Dict[str, Any]) -> str:
    decision = coordinator_output.get("decision", "Pause")
    confidence = coordinator_output.get("confidence_score", 0.5)
    rationale = coordinator_output.get("rationale", "")
    risk_count = len(coordinator_output.get("risk_register", []))
    action_plan = coordinator_output.get("action_plan_24_48h", [])
    top_action = action_plan[0].get("action", "") if action_plan else ""
    llm_reasoning = coordinator_output.get("llm_validation", {}).get("reasoning", "")

    return (
        "You are a Chief of Staff writing an executive incident brief for C-suite distribution.\n"
        "Your brief must be clear enough that a non-technical executive can understand the "
        "situation, the decision made, and the next step — in under 30 seconds of reading.\n\n"
        "Return ONLY valid JSON with this exact schema (no markdown, no prose outside JSON):\n"
        '{"stakeholder_brief": "<3 complete sentences>", '
        '"exec_summary": "<2-3 sentences: what happened, what we decided, what happens next>"}\n\n'
        "Requirements for stakeholder_brief (3 sentences, non-negotiable structure):\n"
        "- Sentence 1: State the incident severity, what product/feature is affected, and the decision.\n"
        "- Sentence 2: State the primary failure signal that drove the decision (cite a real number) "
        "and the immediate action being taken right now.\n"
        "- Sentence 3: State the recovery owner, the resolution window, and the next update checkpoint.\n\n"
        "Requirements for exec_summary:\n"
        "- Written in plain business language — no technical jargon\n"
        "- Must convey urgency proportional to the decision severity\n"
        "- Must not contradict the stakeholder_brief\n\n"
        "Hard constraints:\n"
        "- Do NOT use placeholder text like '[feature name]' or '[timeline]' — use real data\n"
        "- Do NOT soften the message if the decision is Roll Back — be direct\n"
        "- Every sentence must be complete and standalone\n\n"
        f"Decision: {decision}\n"
        f"Confidence: {int(confidence * 100)}%\n"
        f"Risk Items Identified: {risk_count}\n"
        f"Rationale: {rationale[:300]}\n"
        f"Immediate Action: {top_action}\n"
        f"LLM Reasoning: {llm_reasoning}"
    )

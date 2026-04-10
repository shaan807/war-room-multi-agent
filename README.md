# War Room — Multi-Agent Launch Decision System

A production-grade multi-agent system that ingests product launch data (metrics, user feedback, release notes) and outputs a structured go/no-go decision — **Proceed / Pause / Roll Back** — with risk register, action plan, confidence score, and executive brief.

---

## Architecture

Diagram : https://tinyurl.com/263kh93h

Seven specialized agents run in four execution groups with `asyncio` parallelism:

```
Group 1 (parallel):   DataAnalystAgent  +  MarketingAgent  +  SREAgent
Group 2 (parallel):   PMAgent           +  RiskCriticAgent
Group 3 (sequential): CoordinatorAgent  →  deterministic decision + LLM validation
Group 4 (sequential): ExecBriefingAgent →  C-suite stakeholder brief
```

Groups 1 and 2 run fully in parallel using `asyncio.gather()` + `asyncio.to_thread()`. Downstream groups only start once all upstream dependencies resolve.

---

## Design Philosophy

The decision core is **deterministic, not LLM-dependent**. The Coordinator applies a rule-based policy (configurable thresholds in `config/decision_policy.json`) to produce a Proceed / Pause / Roll Back verdict regardless of LLM availability. This ensures reproducibility and auditability.

LLMs are used for two complementary purposes:
1. **Narrative generation** — each specialist agent produces a human-readable analysis from structured tool output
2. **Validation and confidence adjustment** — the Coordinator calls an LLM with all agent summaries to validate the deterministic decision and apply a ±0.1 confidence adjustment

The final `confidence_score` is: `deterministic_base ± sre_health_factor ± llm_adjustment`, clamped to `[0.10, 0.95]`.

If no API keys are set, the pipeline runs fully deterministically — all three scenarios still produce correct decisions.

---

## Agent Roles

| Agent | Owns | Output |
|---|---|---|
| **Data Analyst** | Business KPIs — DAU, signup conversion, d7 retention, support tickets | Trend narrative, critical alerts, warnings |
| **SRE** | Infra SLOs — crash rate, API latency p95, payment failure rate | `infra_health_score` (0–100), `error_budget_burn_rate`, SLO breach status |
| **Marketing/Comms** | User feedback sentiment | Weighted sentiment score, top friction themes, messaging guidance |
| **PM** | Success criteria evaluation | MET / AT RISK / FAILED per criterion, go/no-go framing |
| **Risk/Critic** | Cross-signal risk synthesis | Risk register (up to 8 items), evidence gaps, adversarial critique |
| **Coordinator** | Decision policy enforcement + LLM validation | Final decision, rationale, action plan, confidence score |
| **Executive Briefing** | C-suite communication | 3-sentence stakeholder brief, severity label (Critical / Elevated / Normal) |

### Why 7 agents instead of 4?

The assessment specifies a minimum of 4 specialist agents and explicitly permits additions where justified.

**SRE Agent** — Mixing business KPIs and infrastructure SLOs in one prompt produces muddy narratives. In a real war room, these domains are owned by different people with different mental models. Separating them lets the LLM reason more precisely about each domain. The SRE Agent also computes `infra_health_score` and `error_budget_burn_rate` as deterministic signals that directly influence the Coordinator's confidence calculation.

**Executive Briefing Agent** — The original spec included a static `communication_plan` config template. This agent replaces it with a live, run-specific LLM-generated brief that cites real numbers from the current run. It runs post-Coordinator with full context from all 6 upstream agents.

---

## Tools

| Tool | Purpose |
|---|---|
| `metric_analysis_tool.py` | Aggregates time-series metrics, detects trends, flags anomalies against configurable thresholds |
| `feedback_analysis_tool.py` | Weighted lexicon sentiment scoring with negation window (3-word) and intensifier multipliers |
| `release_notes_tool.py` | Extracts known risks and feature surface area from release notes |
| `html_report_tool.py` | Generates a self-contained HTML report — no external dependencies, single file |

---

## How to Run

### Setup

```bash
cd assessment1_war_room
pip install -r requirements.txt
cp .env.example .env   # add ANTHROPIC_API_KEY or OPENAI_API_KEY
```

### Run a scenario

```bash
python main.py --scenario roll_back
python main.py --scenario pause
python main.py --scenario proceed
```

### Run all three

```bash
python run_demo.py
```

Produces `outputs/demo_summary_latest.json` summarizing all runs.

### Quality checks

```bash
python quality_check.py       # verifies all 3 scenarios produce correct decisions
python pre_submit_check.py    # full compliance gate
python -m pytest tests/ -q    # unit test suite
```

---

## Input Format

Three JSON files per scenario in `data/`:

**`metrics.json`** — 12-day time series for 7 metrics (flat arrays, one value per day):
```json
{
  "days": ["2026-03-28", "...", "2026-04-08"],
  "metrics": {
    "crash_rate":   [0.042, 0.043, ..., 0.119],
    "dau":          [10500, 10820, ..., 10980]
  }
}
```

**`feedback.json`** — List of short user feedback strings:
```json
{ "feedback": ["App keeps crashing on checkout", "Love the new UI!", ...] }
```

**`release_notes.json`** — Feature description + known risks:
```json
{
  "feature": "Smart Checkout Flow v2",
  "known_risks": ["Payment provider timeout under high load", "..."],
  "impacted_surfaces": ["checkout", "payments", "mobile onboarding"]
}
```

---

## Output Format

Each run produces three artifacts:

### 1. Structured JSON — `outputs/final_decision_<scenario>_<run_id>.json`

```json
{
  "decision": "Roll Back",
  "confidence_score": 0.57,
  "rationale": "3 critical alerts: crash_rate, d7_retention, payment_failure_rate. Infra health: 51/100. Burn rate: 0.93x. LLM: agrees — retention freefall is non-recoverable without rollback.",
  "risk_register": [
    { "risk": "crash_rate critical at 0.119", "severity": "high", "mitigation": "Apply hotfix or rollback and monitor hourly." }
  ],
  "action_plan_24_48h": [
    { "action": "Initiate rollback to v2.3.1", "owner": "SRE Lead", "window": "0–2h" }
  ],
  "llm_validation": { "verdict": "agrees", "adjustment": 0.05, "reasoning": "..." },
  "sre_snapshot": { "infra_health_score": 51, "error_budget_burn_rate": 0.93 },
  "stakeholder_brief": "Critical incident declared — ...",
  "severity_label": "Critical"
}
```

### 2. HTML Report — `outputs/report_<scenario>_<run_id>.html`

Self-contained single-file report. Open directly in a browser. Contains:
- Decision badge (color-coded) + confidence gauge
- Metric summary table with trend indicators
- Sentiment bar chart (positive / neutral / negative)
- Risk register with severity color coding
- Action plan cards with owners and time windows
- Collapsible agent narrative sections

### 3. Trace Log — `traces/trace_<run_id>.jsonl`

---

## Traceability

Every pipeline run writes a `.jsonl` file to `traces/`. Each line is a timestamped event:

```json
{ "seq": 10, "timestamp": "2026-04-09T10:23:01.123Z", "run_id": "20260409_102301_abc123", "group": "GROUP1", "component": "SRE Agent", "event": "done", "payload": { "duration_ms": 8234, "infra_health_score": 51, "burn_rate": 0.93 } }
```

Each entry includes a monotonic `seq` number (thread-safe), execution `group` (GROUP1–4 / PIPELINE / TOOLS), `component`, `event`, and a key=value `payload`.

Events captured: `pipeline_started`, `tool_call`/`tool_done` for each tool, `start`/`done` for all 7 agents (with `duration_ms`), `group_done` after each parallel group, `pipeline_completed`.

---

## Design Decisions

**Deterministic core, LLM at the edges** — The decision will never flip because an LLM hallucinated. LLMs enrich the output (narratives, validation, confidence nudge) but the policy logic is rule-based and auditable.

**Domain separation: SRE vs Data Analyst** — Combining infra and business metrics in one prompt dilutes both. The SRE Agent introduces SRE-domain concepts (SLO breach, error budget burn) that would be noise in a business KPI prompt. Separation produces more precise, actionable narratives from each agent.

**Red team agent** — A dedicated Risk/Critic Agent with an adversarial mandate (it is required to challenge at least one finding that looks safe) counteracts optimism bias that naturally emerges when each specialist agent advocates for their own domain.

**Async execution groups** — Group 1 (Data + Marketing + SRE) and Group 2 (PM + Risk) run in parallel. With 3 LLM calls in Group 1 at ~8s each, parallel execution saves ~16s compared to sequential. Groups are dependency-ordered so no data races.

---

## Failure Handling

**LLM retry with exponential backoff** — `llm.py` retries up to 3 times with `1s → 2s → 4s` sleep intervals. On exhaustion, returns a descriptive fallback string — the pipeline continues with degraded narrative quality rather than crashing.

**In-memory response cache** — LLM responses are cached by `SHA256(model + system_prompt + prompt)[:16]`. Repeated calls within a run (e.g., quality checks) return instantly.

**Deterministic fallback** — If all LLM calls fail, the Coordinator still produces a valid decision and full JSON output from rule-based logic alone. `llm_validation.adjustment` defaults to 0.0 on parse failure.

---

## Project Structure

```
assessment1_war_room/
├── agents/
│   ├── coordinator_agent.py     # Decision policy + LLM validation
│   ├── data_analyst_agent.py    # Business KPI analysis
│   ├── sre_agent.py             # Infrastructure SLO analysis        [+added]
│   ├── marketing_agent.py       # Sentiment analysis + comms framing
│   ├── pm_agent.py              # Success criteria evaluation
│   ├── risk_critic_agent.py     # Risk register + adversarial critique
│   └── exec_briefing_agent.py   # C-suite stakeholder brief          [+added]
├── tools/
│   ├── metric_analysis_tool.py
│   ├── feedback_analysis_tool.py
│   ├── release_notes_tool.py
│   └── html_report_tool.py
├── config/
│   ├── decision_policy.json     # Roll Back / Pause / Proceed thresholds
│   ├── metric_thresholds.json   # Per-metric warning/critical thresholds
│   ├── feedback_lexicon.json    # Weighted sentiment word lists
│   ├── action_plans.json        # 24-48h action templates per decision
│   ├── pm_criteria.json         # PM success criteria definitions
│   └── evidence_gaps.json       # Default evidence gap list
├── data/                        # Input scenarios (roll_back / pause / proceed)
├── outputs/                     # Generated JSON + HTML reports
├── traces/                      # JSONL trace logs
├── tests/                       # pytest unit tests
├── main.py                      # Async pipeline entry point
├── llm.py                       # LangChain wrapper + retry + cache
├── prompt_templates.py          # All agent prompt builders
├── trace_logger.py              # JSONL trace writer
├── run_demo.py                  # Run all 3 scenarios
├── quality_check.py             # Decision correctness validation
└── pre_submit_check.py          # Compliance gate
```

---

## Environment Variables

| Variable | Required | Default |
|---|---|---|
| `ANTHROPIC_API_KEY` | Optional (preferred) | — |
| `OPENAI_API_KEY` | Optional (fallback) | — |
| `CLAUDE_MODEL` | Optional | `claude-3-5-sonnet-latest` |
| `OPENAI_MODEL` | Optional | `gpt-4o-mini` |

> The system runs fully without API keys. Decision logic is deterministic. LLM narratives are replaced with structured fallback text.

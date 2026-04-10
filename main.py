import argparse
import asyncio
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict
from uuid import uuid4

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

from agents.coordinator_agent import CoordinatorAgent, _merge_metric_summaries
from agents.data_analyst_agent import DataAnalystAgent
from agents.exec_briefing_agent import ExecBriefingAgent
from agents.marketing_agent import MarketingAgent
from agents.pm_agent import PMAgent
from agents.risk_critic_agent import RiskCriticAgent
from agents.sre_agent import SREAgent
from tools.html_report_tool import generate_html_report
from tools.release_notes_tool import analyze_release_notes
from trace_logger import TraceLogger


def _load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _ensure_dirs(base_dir: Path) -> None:
    (base_dir / "outputs").mkdir(exist_ok=True)
    (base_dir / "traces").mkdir(exist_ok=True)


def _scenario_files(scenario: str) -> Dict[str, str]:
    scenario_map = {
        "roll_back": {
            "metrics": "metrics.json",
            "feedback": "feedback.json",
        },
        "pause": {
            "metrics": "metrics_pause.json",
            "feedback": "feedback_pause.json",
        },
        "proceed": {
            "metrics": "metrics_proceed.json",
            "feedback": "feedback_proceed.json",
        },
    }
    if scenario not in scenario_map:
        raise ValueError(f"Unsupported scenario: {scenario}")
    return scenario_map[scenario]


def _validate_inputs(
    metrics_payload: Dict[str, Any],
    feedback_payload: Dict[str, Any],
    release_notes_payload: Dict[str, Any],
) -> None:
    metrics = metrics_payload.get("metrics", {})
    feedback = feedback_payload.get("feedback", [])

    if len(metrics) < 6:
        raise ValueError("Assessment guardrail failed: metrics.json must include at least 6 metrics.")
    if len(feedback) < 20:
        raise ValueError("Assessment guardrail failed: feedback.json must include at least 20 feedback entries.")
    if "known_risks" not in release_notes_payload:
        raise ValueError("Assessment guardrail failed: release_notes.json must include known_risks.")


_VALID_DECISIONS = {"Proceed", "Pause", "Roll Back"}

# Fields that must exist, be non-empty, and satisfy a type constraint.
# Format: field_name -> (expected_type, allow_empty)
#   allow_empty=False means "" / [] / {} all raise.
_REQUIRED_FIELDS: Dict[str, tuple] = {
    "decision":                    (str,   False),
    "rationale":                   (str,   False),
    "risk_register":               (list,  False),
    "action_plan_24_48h":          (list,  False),
    "communication_plan":          (dict,  False),
    "confidence_score":            (float, False),
    "what_would_increase_confidence": (list, True),  # may legitimately be empty
}


def _validate_final_output(final_output: Dict[str, Any]) -> None:
    errors: list = []

    # 1. Presence + type + emptiness checks
    for field, (expected_type, allow_empty) in _REQUIRED_FIELDS.items():
        if field not in final_output:
            errors.append(f"'{field}' is missing")
            continue

        value = final_output[field]

        # confidence_score can come back as int from deterministic path
        if field == "confidence_score" and isinstance(value, int):
            final_output[field] = float(value)
            value = final_output[field]

        if not isinstance(value, expected_type):
            errors.append(
                f"'{field}' must be {expected_type.__name__}, got {type(value).__name__}"
            )
            continue

        if not allow_empty and not value and value != 0:
            errors.append(f"'{field}' must not be empty")

    if errors:
        raise ValueError("Final output validation failed:\n  - " + "\n  - ".join(errors))

    # 2. Decision enum check
    if final_output["decision"] not in _VALID_DECISIONS:
        raise ValueError(
            f"'decision' must be one of {sorted(_VALID_DECISIONS)}, "
            f"got '{final_output['decision']}'"
        )

    # 3. Clamp confidence_score to [0.0, 1.0]
    raw = final_output["confidence_score"]
    clamped = max(0.0, min(1.0, raw))
    if clamped != raw:
        print(f"  [validation] confidence_score {raw} clamped to {clamped}")
    final_output["confidence_score"] = clamped


async def _timed(coro: Any) -> tuple:
    """Wrap an awaitable and return (result, duration_ms)."""
    t = time.perf_counter()
    result = await coro
    return result, round((time.perf_counter() - t) * 1000)


async def run_pipeline_async(scenario: str = "roll_back") -> Dict[str, Any]:
    """Async pipeline with parallel agent execution for improved throughput.

    Execution order:
    - Group 1 (parallel): DataAnalystAgent + MarketingAgent + SREAgent  -- all independent
    - Group 2 (parallel): PMAgent + RiskCriticAgent                     -- depend on Group 1
    - Group 3 (sequential): CoordinatorAgent                            -- depends on all above
    - Group 4 (sequential): ExecBriefingAgent                           -- depends on Coordinator
    """
    base_dir = Path(__file__).resolve().parent
    _ensure_dirs(base_dir)

    run_id = f"{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')}_{uuid4().hex[:6]}"
    trace = TraceLogger(run_id=run_id, trace_dir=str(base_dir / "traces"))
    selected_files = _scenario_files(scenario)

    metrics_payload = _load_json(base_dir / "data" / selected_files["metrics"])
    feedback_payload = _load_json(base_dir / "data" / selected_files["feedback"])
    release_notes_payload = _load_json(base_dir / "data" / "release_notes.json")

    _validate_inputs(metrics_payload, feedback_payload, release_notes_payload)

    # Print a trace header so the reviewer can orient quickly
    print(f"\n  {'-' * 88}")
    print(f"  TRACE  run_id={run_id}  scenario={scenario}")
    print(f"  {'seq':<3} | {'group':<8} | {'component':<32} | {'event':<18}  key=value ...")
    print(f"  {'-' * 88}")

    trace.log("Pipeline", "pipeline_started", {"scenario": scenario, "run_id": run_id})

    data_agent = DataAnalystAgent()
    marketing_agent = MarketingAgent()
    sre_agent = SREAgent()
    pm_agent = PMAgent()
    risk_agent = RiskCriticAgent()
    coordinator = CoordinatorAgent()
    exec_briefing_agent = ExecBriefingAgent()

    # -- Group 1: Data + Marketing + SRE run in parallel -------------------
    # Log tool_call entries before dispatching so the trace shows what each agent invokes
    t0 = time.perf_counter()
    trace.log(data_agent.name, "tool_call", {"tool": "metric_analysis_tool.analyze_metrics", "scope": "business KPIs"}, group="GROUP1")
    trace.log(sre_agent.name, "tool_call", {"tool": "metric_analysis_tool.analyze_metrics", "scope": "infra SLOs"}, group="GROUP1")
    trace.log(marketing_agent.name, "tool_call", {"tool": "feedback_analysis_tool.analyze_feedback", "entries": len(feedback_payload.get("feedback", []))}, group="GROUP1")
    trace.log(data_agent.name, "start", {"inputs": "metrics_payload (business KPIs only)"}, group="GROUP1")
    trace.log(sre_agent.name, "start", {"inputs": "metrics_payload (infra SLOs only)"}, group="GROUP1")
    trace.log(marketing_agent.name, "start", {"inputs": f"feedback_entries n={len(feedback_payload.get('feedback', []))}"}, group="GROUP1")

    (data_output, data_ms), (marketing_output, mkt_ms), (sre_output, sre_ms) = await asyncio.gather(
        _timed(asyncio.to_thread(data_agent.run, metrics_payload)),
        _timed(asyncio.to_thread(marketing_agent.run, feedback_payload.get("feedback", []))),
        _timed(asyncio.to_thread(sre_agent.run, metrics_payload)),
    )

    trace.log(data_agent.name, "done", {
        "duration_ms": data_ms,
        "critical_alerts": len(data_output["metric_summary"].get("critical_alerts", [])),
        "warnings": len(data_output["metric_summary"].get("warnings", [])),
    }, group="GROUP1")
    trace.log(marketing_agent.name, "done", {
        "duration_ms": mkt_ms,
        "negative_ratio": marketing_output["feedback_summary"].get("negative_ratio"),
        "top_issue": (marketing_output["feedback_summary"].get("top_issues") or [["none", 0]])[0][0],
    }, group="GROUP1")
    trace.log(sre_agent.name, "done", {
        "duration_ms": sre_ms,
        "infra_health_score": sre_output["infra_health_score"],
        "burn_rate": sre_output["error_budget_burn_rate"],
        "infra_critical_alerts": len(sre_output["infra_metric_summary"].get("critical_alerts", [])),
    }, group="GROUP1")
    group1_ms = round((time.perf_counter() - t0) * 1000)
    trace.log("Pipeline", "group_done", {"group": "GROUP1", "elapsed_ms": group1_ms, "agents": 3})

    # -- Release notes tool call (sync, between groups) ---------------------
    trace.log("Release Notes Tool", "tool_call", {"tool": "release_notes_tool.analyze_release_notes"}, group="TOOLS")
    release_notes_summary = analyze_release_notes(release_notes_payload)
    trace.log("Release Notes Tool", "tool_done", {
        "risk_count": release_notes_summary.get("risk_count", 0),
        "known_risks": release_notes_summary.get("known_risks", []),
    }, group="TOOLS")

    # -- Merged metric view for Group 2 (PM + Risk need full picture) -------
    merged_metric_summary = _merge_metric_summaries(
        data_output["metric_summary"],
        sre_output["infra_metric_summary"],
    )
    merged_data_output = {**data_output, "metric_summary": merged_metric_summary}

    # -- Group 2: PM + Risk run in parallel ---------------------------------
    t1 = time.perf_counter()
    trace.log(pm_agent.name, "start", {"inputs": "metric_summary + feedback_summary + pm_criteria"}, group="GROUP2")
    trace.log(risk_agent.name, "start", {"inputs": "metric_summary + feedback_summary + release_notes"}, group="GROUP2")

    (pm_output, pm_ms), (risk_output, risk_ms) = await asyncio.gather(
        _timed(asyncio.to_thread(pm_agent.run, merged_data_output, marketing_output)),
        _timed(asyncio.to_thread(risk_agent.run, merged_data_output, marketing_output, release_notes_summary)),
    )

    trace.log(pm_agent.name, "done", {
        "duration_ms": pm_ms,
        "criteria_evaluated": len(pm_output.get("success_criteria", {})),
    }, group="GROUP2")
    trace.log(risk_agent.name, "done", {
        "duration_ms": risk_ms,
        "risk_items": len(risk_output.get("risk_register", [])),
        "evidence_gaps": len(risk_output.get("evidence_gaps", [])),
    }, group="GROUP2")
    group2_ms = round((time.perf_counter() - t1) * 1000)
    trace.log("Pipeline", "group_done", {"group": "GROUP2", "elapsed_ms": group2_ms, "agents": 2})

    # -- Group 3: Coordinator (sequential, depends on all above) ------------
    t2 = time.perf_counter()
    trace.log(coordinator.name, "start", {"inputs": "data + marketing + pm + risk + sre outputs"}, group="GROUP3")
    final_output = coordinator.run(data_output, marketing_output, pm_output, risk_output, sre_output)
    _validate_final_output(final_output)
    coord_ms = round((time.perf_counter() - t2) * 1000)
    trace.log(coordinator.name, "done", {
        "duration_ms": coord_ms,
        "decision": final_output.get("decision"),
        "confidence_score": final_output.get("confidence_score"),
        "llm_verdict": final_output.get("llm_validation", {}).get("verdict"),
    }, group="GROUP3")

    # -- Group 4: Executive Briefing (sequential, depends on Coordinator) ---
    t3 = time.perf_counter()
    trace.log(exec_briefing_agent.name, "start", {"inputs": "coordinator_output (decision + rationale + risk_register)"}, group="GROUP4")
    exec_output = exec_briefing_agent.run(final_output)
    final_output["stakeholder_brief"] = exec_output["stakeholder_brief"]
    final_output["severity_label"] = exec_output["severity_label"]
    final_output["exec_summary"] = exec_output["exec_summary"]
    exec_ms = round((time.perf_counter() - t3) * 1000)
    trace.log(exec_briefing_agent.name, "done", {
        "duration_ms": exec_ms,
        "severity_label": exec_output["severity_label"],
    }, group="GROUP4")

    # -- Persist JSON output ------------------------------------------------
    output_path = base_dir / "outputs" / f"final_decision_{scenario}_{run_id}.json"
    with output_path.open("w", encoding="utf-8") as f:
        json.dump(final_output, f, indent=2, ensure_ascii=True)

    # -- Generate HTML visualization report --------------------------------
    report_path = base_dir / "outputs" / f"report_{scenario}_{run_id}.html"
    generate_html_report(
        final_output=final_output,
        scenario=scenario,
        run_id=run_id,
        output_path=report_path,
    )

    total_ms = round((time.perf_counter() - t0) * 1000)
    trace.log("Pipeline", "pipeline_completed", {
        "decision": final_output.get("decision"),
        "confidence_score": final_output.get("confidence_score"),
        "total_ms": total_ms,
        "output_path": str(output_path),
        "report_path": str(report_path),
    })
    print(f"  {'-' * 88}\n")

    return {
        "run_id": run_id,
        "scenario": scenario,
        "output_path": str(output_path),
        "report_path": str(report_path),
        "trace_path": str(base_dir / "traces" / f"trace_{run_id}.jsonl"),
        "final_output": final_output,
        "total_ms": total_ms,
    }


def run_pipeline(scenario: str = "roll_back") -> Dict[str, Any]:
    """Synchronous entry point -- wraps the async pipeline for backward compatibility."""
    return asyncio.run(run_pipeline_async(scenario))


def _print_rich(result: Dict[str, Any]) -> None:
    from rich.console import Console
    from rich.panel import Panel
    from rich.table import Table
    from rich.text import Text
    from rich import box

    console = Console(force_terminal=True, highlight=False, width=120)
    fo = result["final_output"]
    decision = fo["decision"]

    # -- Decision banner ---------------------------------------------------
    decision_color = {"Roll Back": "bold red", "Pause": "bold yellow", "Proceed": "bold green"}.get(decision, "white")
    console.print()
    console.print(Panel(
        Text(f"  {decision}  ", justify="center", style=decision_color),
        title="[bold white]WAR ROOM DECISION[/bold white]",
        border_style=decision_color.split()[-1],
        padding=(1, 4),
    ))

    # -- Confidence + SRE health -------------------------------------------
    conf = fo["confidence_score"]
    conf_pct = int(conf * 100)
    bar_filled = int(conf_pct / 5)
    bar = "[green]" + "#" * bar_filled + "[/green][dim]" + "-" * (20 - bar_filled) + "[/dim]"
    console.print(f"\n  [bold]Confidence:[/bold]  [{bar}]  [bold cyan]{conf_pct}%[/bold cyan]")

    sre = fo.get("sre_snapshot", {})
    health = sre.get("infra_health_score", 100)
    burn = sre.get("error_budget_burn_rate", 0.0)
    health_color = "green" if health >= 80 else ("yellow" if health >= 50 else "red")
    burn_color = "green" if burn <= 0.8 else ("yellow" if burn <= 1.0 else "red")
    console.print(
        f"  [bold]Infra Health:[/bold] [{health_color}]{health}/100[/{health_color}]   "
        f"[bold]Error Budget Burn:[/bold] [{burn_color}]{burn}x[/{burn_color}]"
    )
    console.print(f"  [dim]{fo['rationale'][:200]}...[/dim]\n")

    # -- Risk register -----------------------------------------------------
    risk_table = Table(title="Risk Register", box=box.ASCII2, border_style="dim", show_lines=True)
    risk_table.add_column("Severity", style="bold", width=10)
    risk_table.add_column("Risk", width=52)
    risk_table.add_column("Mitigation", width=38)
    sev_color = {"high": "red", "medium": "yellow", "low": "green"}
    for r in fo["risk_register"]:
        sev = r.get("severity", "low")
        risk_table.add_row(
            f"[{sev_color.get(sev,'white')}]{sev.upper()}[/{sev_color.get(sev,'white')}]",
            r.get("risk", ""),
            r.get("mitigation", ""),
        )
    console.print(risk_table)

    # -- Action plan -------------------------------------------------------
    action_table = Table(title="24-48h Action Plan", box=box.ASCII2, border_style="dim", show_lines=True)
    action_table.add_column("Window", style="cyan", width=10)
    action_table.add_column("Owner", style="bold", width=22)
    action_table.add_column("Action", width=56)
    for a in fo["action_plan_24_48h"]:
        action_table.add_row(a.get("window", ""), a.get("owner", ""), a.get("action", ""))
    console.print(action_table)

    # -- LLM validation ----------------------------------------------------
    llm = fo.get("llm_validation", {})
    verdict_color = "green" if llm.get("verdict") == "agrees" else "yellow"
    console.print(Panel(
        f"[{verdict_color}]Verdict:[/{verdict_color}] {llm.get('verdict','--').upper()}   "
        f"[cyan]Adjustment:[/cyan] {llm.get('adjustment', 0):+.3f}\n"
        f"[dim]{llm.get('reasoning','--')}[/dim]",
        title="[bold white]LLM Validation (Claude)[/bold white]",
        border_style=verdict_color,
    ))

    # -- Executive stakeholder brief ---------------------------------------
    severity = fo.get("severity_label", "")
    sev_color_map = {"Critical": "red", "Elevated": "yellow", "Normal": "green"}
    sev_col = sev_color_map.get(severity, "white")
    brief = fo.get("stakeholder_brief", "")
    console.print(Panel(
        f"[bold {sev_col}]Severity: {severity}[/bold {sev_col}]\n\n[italic]{brief}[/italic]",
        title="[bold white]Executive Stakeholder Brief[/bold white]",
        border_style=sev_col,
    ))

    # -- Footer ------------------------------------------------------------
    console.print(f"\n  [bold]Scenario:[/bold]       [cyan]{result['scenario']}[/cyan]")
    console.print(f"  [bold]Pipeline time:[/bold]  [cyan]{result['total_ms']} ms[/cyan]")
    console.print(f"  [bold]Output:[/bold]         [dim]{result['output_path']}[/dim]")
    console.print(f"  [bold]Trace:[/bold]          [dim]{result['trace_path']}[/dim]\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Assessment 1 war-room pipeline")
    parser.add_argument(
        "--scenario",
        choices=["roll_back", "pause", "proceed"],
        default="roll_back",
        help="Select demo scenario for decision generation",
    )
    args = parser.parse_args()

    result = run_pipeline(scenario=args.scenario)
    _print_rich(result)

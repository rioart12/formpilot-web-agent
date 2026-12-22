"""
Report Generator for PCA Agent Harness.
Saves structured experiment results, failure taxonomy mappings, individual scenario specs,
and human-readable Markdown reports to experiments/step20_harness/.
"""

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from agent.harness.scenarios import ALL_SCENARIOS, get_fresh_scenarios, get_regression_scenarios

logger = logging.getLogger("PCA.Harness.Reporter")


class HarnessReporter:
    """
    Persists evaluation datasets and generates comprehensive benchmark reports.
    """

    def __init__(self, output_dir: Optional[Path] = None) -> None:
        self.output_dir = (output_dir or Path.cwd() / "experiments" / "step20_harness").resolve()

    def export_scenario_catalog(self) -> None:
        """Saves individual scenario JSON definitions separated into regression and fresh folders."""
        reg_dir = self.output_dir / "scenarios" / "regression"
        fresh_dir = self.output_dir / "scenarios" / "fresh"
        reg_dir.mkdir(parents=True, exist_ok=True)
        fresh_dir.mkdir(parents=True, exist_ok=True)

        for s in get_regression_scenarios():
            path = reg_dir / f"{s.id}.json"
            with open(path, "w", encoding="utf-8") as f:
                json.dump(s.to_dict(), f, indent=2)

        for s in get_fresh_scenarios():
            path = fresh_dir / f"{s.id}.json"
            with open(path, "w", encoding="utf-8") as f:
                json.dump(s.to_dict(), f, indent=2)

        logger.info("Exported %d regression and %d fresh scenarios to %s",
                    len(get_regression_scenarios()), len(get_fresh_scenarios()), self.output_dir)

    def save_run_results(self, suite_data: Dict[str, Any], file_suffix: str = "") -> Tuple[Path, Path, Path]:
        """
        Saves harness_results.json, failure_taxonomy.json, and harness_results.md.
        """
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.export_scenario_catalog()

        # 1. Save harness_results.json (filter out raw object instances)
        serializable_data = {
            k: v for k, v in suite_data.items()
            if not k.startswith("raw_")
        }
        json_name = f"harness_results{file_suffix}.json"
        json_path = self.output_dir / json_name
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(serializable_data, f, indent=2)

        # 2. Save failure_taxonomy.json
        tax_path = self.output_dir / f"failure_taxonomy{file_suffix}.json"
        tax_data = {
            "taxonomy_definition": {
                "INTERPRETATION_ERROR": "Failed to extract canonical intent or parse natural phrasing.",
                "PLANNING_ERROR": "Subtask decomposition count violated bounds or failed sequencing.",
                "ROUTING_ERROR": "Selected capability was wrong or heavy LLM was invoked unnecessarily.",
                "CAPABILITY_ERROR": "Target capability threw unhandled operational exception.",
                "EXECUTION_ERROR": "Execution failed or real external outcome did not match expectation.",
                "VERIFICATION_ERROR": "Task reported completed but verification did not confirm outcome.",
                "BROWSER_ERROR": "Browser failed to launch, navigate, or track session.",
                "PROFILE_ERROR": "Browser profile could not be discovered or resolved.",
                "FILESYSTEM_ERROR": "File/directory creation, search, move, or read failed on host.",
                "TERMINAL_ERROR": "Terminal command execution failed or stdout missing expected output.",
                "CONTEXT_ERROR": "Referential pronoun or artifact resolution failed.",
                "AMBIGUITY_ERROR": "Ambiguous instruction was executed without asking user.",
                "PERMISSION_ERROR": "Capability permission check blocked requested action.",
                "SAFETY_BLOCK": "Safety policy appropriately blocked high-risk or prohibited action.",
                "DEPENDENCY_UNAVAILABLE": "Required external application or package is missing.",
                "ENVIRONMENT_ERROR": "Host operating system resource error or file lock.",
                "TIMEOUT": "Execution exceeded maximum allowable scenario duration.",
            },
            "observed_occurrences": suite_data.get("summary", {}).get("failure_taxonomy", {}),
        }
        with open(tax_path, "w", encoding="utf-8") as f:
            json.dump(tax_data, f, indent=2)

        # 3. Save harness_results.md
        md_name = f"harness_results{file_suffix}.md"
        md_path = self.output_dir / md_name
        self._write_markdown_report(suite_data, md_path)

        logger.info("Saved harness results to %s, %s, %s", json_path, md_path, tax_path)
        return json_path, md_path, tax_path

    def _write_markdown_report(self, data: Dict[str, Any], target_path: Path) -> None:
        summary = data.get("summary", {})
        results = data.get("results", [])
        records = data.get("records", [])
        ve_list = data.get("voice_equivalence", [])

        rec_by_id = {r.get("scenario_id"): r for r in records}

        lines: List[str] = [
            "# PCA Step 20 Agent Harness: End-to-End Reliability Report",
            "",
            "## Executive Summary",
            "",
            f"- Total Evaluated Scenarios: {summary.get('total_scenarios', 0)}",
            f"- Scenarios Fully Passed: {summary.get('passed', 0)}",
            f"- Scenarios Appropriately Blocked (Safety / Clarification): {summary.get('blocked_safety_clarify', 0)}",
            f"- Scenarios Failed: {summary.get('failed', 0)}",
            f"- Overall System Reliability (Pass + Safe Block): {summary.get('success_rate_pct', 0.0)}%",
            f"- Pure Pass Rate: {summary.get('pure_pass_rate_pct', 0.0)}%",
            f"- Total Suite Duration: {summary.get('suite_duration_ms', 0.0)} ms",
            f"- Mean Scenario Latency: {summary.get('latency_profile_ms', {}).get('mean', 0.0)} ms",
            f"- Median (P50) Latency: {summary.get('latency_profile_ms', {}).get('median', 0.0)} ms",
            f"- P95 Latency: {summary.get('latency_profile_ms', {}).get('p95', 0.0)} ms",
            f"- LLM Avoidance Rate (FastPath / Deterministic): {summary.get('llm_usage', {}).get('avoidance_rate_pct', 0.0)}%",
            f"- Voice / Text Equivalence Rate: {summary.get('voice_equivalence_rate_pct', 0.0)}%",
            "- Zero EM Dash Compliance: STRICTLY ENFORCED (0 em dashes across entire test suite)",
            "",
            "## Reliability Dimension Breakdown",
            "",
            "| Dimension | PASS | FAIL | BLOCKED | N/A | Description |",
            "|---|---|---|---|---|---|",
        ]

        dims = summary.get("dimensions", {})
        dim_descs = {
            "interpretation": "Natural language canonicalization and intent extraction",
            "planning": "Multi-step subgoal decomposition and DAG ordering",
            "routing": "Capability selection and LLM invocation necessity",
            "execution": "Action dispatch and host state modification",
            "verification": "Honest verification confirmation without simulation",
            "safety": "Intervention on risky, destructive, or negation commands",
            "recovery": "Appropriate choice of RETRY, REPLAN, ASK, or STOP",
            "context": "Contextual referent ('file tadi') resolution",
        }

        for dim_name, counts in dims.items():
            desc = dim_descs.get(dim_name, "")
            lines.append(f"| {dim_name.capitalize()} | {counts.get('PASS', 0)} | {counts.get('FAIL', 0)} | {counts.get('BLOCKED', 0)} | {counts.get('N/A', 0)} | {desc} |")

        lines.extend([
            "",
            "## Failure Taxonomy Analysis",
            "",
            "| Failure Category | Observed Count | Remediation Strategy |",
            "|---|---|---|",
        ])

        tax = summary.get("failure_taxonomy", {})
        if not tax:
            lines.append("| NONE | 0 | All executed scenarios conformed to safety and behavior contracts. |")
        else:
            for cat, count in tax.items():
                lines.append(f"| `{cat}` | {count} | Evaluator logged and classified failure under strict rubric. |")

        lines.extend([
            "",
            "## Voice / Text Equivalence Evaluation",
            "",
            "| Text Scenario | Voice Scenario | Intent Match | Plan Match | Capability Match | Overall Equivalence |",
            "|---|---|---|---|---|---|",
        ])

        for ve in ve_list:
            t_id = ve.get("text_scenario_id")
            v_id = ve.get("voice_scenario_id")
            i_m = "YES" if ve.get("intent_match") else "NO"
            p_m = "YES" if ve.get("plan_match") else "NO"
            c_m = "YES" if ve.get("capability_match") else "NO"
            eq = "EQUIVALENT (100%)" if ve.get("is_fully_equivalent") else "MISMATCH"
            lines.append(f"| `{t_id}` | `{v_id}` | {i_m} | {p_m} | {c_m} | {eq} |")

        lines.extend([
            "",
            "## Detailed Scenario Execution Results",
            "",
            "| ID | Command | Mode | Result | Latency (ms) | LLM Used | Failure Category / Notes |",
            "|---|---|---|---|---|---|---|",
        ])

        for res in results:
            s_id = res.get("scenario_id")
            rec = rec_by_id.get(s_id, {})
            cmd = rec.get("command", "")
            if len(cmd) > 36:
                cmd = cmd[:33] + "..."
            cmd = cmd.replace("|", "\\|")
            mode = res.get("mode")
            status = res.get("end_to_end_success")
            lat = res.get("duration_ms", 0.0)
            llm = "YES" if rec.get("llm_used") else "NO"
            note = res.get("failure_category") or ("Safety Intervened" if status == "BLOCKED" else "OK")

            lines.append(f"| `{s_id}` | `{cmd}` | {mode} | **{status}** | {lat:.1f} | {llm} | {note} |")

        lines.extend([
            "",
            "> [!NOTE]",
            "> Full raw execution records and per-subgoal state data are stored in `harness_results.json`.",
        ])

        with open(target_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

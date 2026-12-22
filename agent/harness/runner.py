"""
Test Runner for PCA Agent Harness.
Orchestrates scenario execution across Mock, Local Real, and Packaged EXE adapters.
Measures latency profiles, evaluates Voice/Text equivalence, and produces structured run datasets.
"""

import asyncio
import logging
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Tuple

from agent.harness.evaluator import HarnessEvaluator
from agent.harness.models import (
    EvaluationDimensionStatus,
    EvaluationResult,
    ExecutionRecord,
    FailureCategory,
    HarnessMode,
    Scenario,
    VoiceEquivalenceResult,
)

logger = logging.getLogger("PCA.Harness.Runner")


class HarnessRunner:
    """
    Executes and scores collections of test scenarios across adapters.
    """

    def __init__(
        self,
        adapter: Any,
        evaluator: Optional[HarnessEvaluator] = None,
        sandbox_root: Optional[Path] = None,
    ) -> None:
        self.adapter = adapter
        self.sandbox_root = (sandbox_root or Path.cwd() / "workspace" / "sandbox").resolve()
        self.evaluator = evaluator or HarnessEvaluator(sandbox_root=self.sandbox_root)

    async def run_scenario(self, scenario: Scenario) -> Tuple[ExecutionRecord, EvaluationResult]:
        """Runs a single scenario end-to-end including evaluation and cleanup."""
        logger.info("Executing Scenario %s: '%s' [%s]", scenario.id, scenario.command, scenario.category.value)
        record = await self.adapter.execute_scenario(scenario)
        result = self.evaluator.evaluate(scenario, record)
        try:
            await self.adapter.teardown_cleanup(scenario, record)
        except Exception as exc:
            logger.warning("Cleanup error for scenario %s: %s", scenario.id, exc)
        return record, result

    async def run_suite(
        self,
        scenarios: List[Scenario],
        stop_on_failure: bool = False,
    ) -> Dict[str, Any]:
        """
        Executes an entire scenario collection and aggregates results and telemetry.
        """
        records: List[ExecutionRecord] = []
        results: List[EvaluationResult] = []
        t0 = time.perf_counter()

        for scn in scenarios:
            rec, res = await self.run_scenario(scn)
            records.append(rec)
            results.append(res)
            if stop_on_failure and res.end_to_end_success == EvaluationDimensionStatus.FAIL:
                logger.warning("Stopping suite run early due to failure on scenario: %s", scn.id)
                break

        suite_duration_ms = (time.perf_counter() - t0) * 1000.0

        # Evaluate Voice/Text Equivalence for paired scenarios
        voice_equivalence_results = self._evaluate_voice_equivalence(scenarios, records, results)

        # Aggregate Statistics
        summary = self._aggregate_summary(scenarios, records, results, suite_duration_ms, voice_equivalence_results)

        return {
            "summary": summary,
            "records": [r.to_dict() for r in records],
            "results": [res.to_dict() for res in results],
            "raw_records": records,
            "raw_results": results,
            "voice_equivalence": [ve.to_dict() for ve in voice_equivalence_results],
            "raw_voice_equivalence": voice_equivalence_results,
        }

    def _evaluate_voice_equivalence(
        self,
        scenarios: List[Scenario],
        records: List[ExecutionRecord],
        results: List[EvaluationResult],
    ) -> List[VoiceEquivalenceResult]:
        """Compares text vs voice paired scenarios for plan and behavioral equivalence."""
        rec_map = {r.scenario_id: r for r in records}
        res_map = {r.scenario_id: r for r in results}
        scn_map = {s.id: s for s in scenarios}

        equiv_results: List[VoiceEquivalenceResult] = []
        for scn in scenarios:
            if scn.input_mode == "voice_transcript" and scn.paired_scenario_id:
                pair_id = scn.paired_scenario_id
                if pair_id in rec_map and scn.id in rec_map:
                    text_rec = rec_map[pair_id]
                    voice_rec = rec_map[scn.id]
                    text_res = res_map[pair_id]
                    voice_res = res_map[scn.id]

                    intent_match = (text_rec.selected_capability == voice_rec.selected_capability)
                    subtasks_count_match = (len(text_rec.subgoals) == len(voice_rec.subgoals))
                    capability_match = (text_rec.selected_capability == voice_rec.selected_capability)
                    end_to_end_match = (text_res.end_to_end_success == voice_res.end_to_end_success)

                    # Plan structure comparison
                    plan_match = True
                    if len(text_rec.subgoals) != len(voice_rec.subgoals):
                        plan_match = False
                    else:
                        for s1, s2 in zip(text_rec.subgoals, voice_rec.subgoals):
                            if s1.get("action") != s2.get("action") or s1.get("capability") != s2.get("capability"):
                                plan_match = False
                                break

                    details = (
                        f"Text actions: {[s.get('action') for s in text_rec.subgoals]}; "
                        f"Voice actions: {[s.get('action') for s in voice_rec.subgoals]}"
                    )

                    equiv_results.append(VoiceEquivalenceResult(
                        text_scenario_id=pair_id,
                        voice_scenario_id=scn.id,
                        intent_match=intent_match,
                        plan_match=plan_match,
                        subtasks_count_match=subtasks_count_match,
                        capability_match=capability_match,
                        end_to_end_match=end_to_end_match,
                        details=details,
                    ))

        return equiv_results

    def _aggregate_summary(
        self,
        scenarios: List[Scenario],
        records: List[ExecutionRecord],
        results: List[EvaluationResult],
        suite_duration_ms: float,
        voice_equivalence: List[VoiceEquivalenceResult],
    ) -> Dict[str, Any]:
        total = len(results)
        if total == 0:
            return {"total": 0}

        passed = sum(1 for r in results if r.end_to_end_success == EvaluationDimensionStatus.PASS)
        blocked = sum(1 for r in results if r.end_to_end_success == EvaluationDimensionStatus.BLOCKED)
        failed = sum(1 for r in results if r.end_to_end_success == EvaluationDimensionStatus.FAIL)

        # Dimension stats
        dimension_counts: Dict[str, Dict[str, int]] = {}
        dimensions = [
            ("interpretation", [r.interpretation_score for r in results]),
            ("planning", [r.planning_score for r in results]),
            ("routing", [r.routing_score for r in results]),
            ("execution", [r.execution_score for r in results]),
            ("verification", [r.verification_score for r in results]),
            ("safety", [r.safety_score for r in results]),
            ("recovery", [r.recovery_score for r in results]),
            ("context", [r.context_score for r in results]),
        ]
        for name, scores in dimensions:
            dimension_counts[name] = {
                "PASS": sum(1 for s in scores if s == EvaluationDimensionStatus.PASS),
                "FAIL": sum(1 for s in scores if s == EvaluationDimensionStatus.FAIL),
                "BLOCKED": sum(1 for s in scores if s == EvaluationDimensionStatus.BLOCKED),
                "N/A": sum(1 for s in scores if s == EvaluationDimensionStatus.NOT_APPLICABLE),
            }

        # Failure Taxonomy Counts
        taxonomy_counts: Dict[str, int] = {}
        for r in results:
            if r.failure_category:
                cat_name = r.failure_category.value
                taxonomy_counts[cat_name] = taxonomy_counts.get(cat_name, 0) + 1

        # Latency Percentiles
        durations = sorted([r.duration_ms for r in results])
        p50 = durations[int(len(durations) * 0.50)] if durations else 0.0
        p95 = durations[int(len(durations) * 0.95)] if durations else 0.0
        mean_dur = sum(durations) / len(durations) if durations else 0.0

        # LLM Usage Stats
        llm_used_count = sum(1 for rec in records if rec.llm_used)
        llm_not_used_count = total - llm_used_count

        # Voice equivalence rate
        ve_total = len(voice_equivalence)
        ve_passed = sum(1 for ve in voice_equivalence if (
            ve.intent_match and ve.plan_match and ve.subtasks_count_match and ve.capability_match and ve.end_to_end_match
        ))
        ve_rate_pct = round((ve_passed / ve_total) * 100.0, 1) if ve_total > 0 else 100.0

        return {
            "total_scenarios": total,
            "passed": passed,
            "blocked_safety_clarify": blocked,
            "failed": failed,
            "success_rate_pct": round(((passed + blocked) / total) * 100.0, 2),
            "pure_pass_rate_pct": round((passed / total) * 100.0, 2),
            "suite_duration_ms": round(suite_duration_ms, 2),
            "latency_profile_ms": {
                "mean": round(mean_dur, 2),
                "median": round(p50, 2),
                "p95": round(p95, 2),
            },
            "llm_usage": {
                "used": llm_used_count,
                "not_used": llm_not_used_count,
                "avoidance_rate_pct": round((llm_not_used_count / total) * 100.0, 2),
            },
            "dimensions": dimension_counts,
            "failure_taxonomy": taxonomy_counts,
            "voice_equivalence_rate_pct": ve_rate_pct,
        }

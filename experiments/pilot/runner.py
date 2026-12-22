"""
Phase 11: Empirical Pilot Evaluation Runner for ASD-Agent
Executes the standardized pilot evaluation matrix on DynamicFormBench:
- Evaluates B1, B3, and ASD-Agent (+ diagnostic P0/P1/P2 and ablations A0/A1/A3/A4/A7)
- 24 forms across categories F1-F6
- Enforces strict ground-truth isolation and clean browser page reset per trial
- Outputs trial JSONs, pilot_results.csv, and pilot_summary.csv
"""

import asyncio
import csv
import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple

from playwright.async_api import async_playwright, Browser, BrowserContext, Page

from asd_agent.agents.reactive_agent import ReactiveAgent
from asd_agent.agents.random_explorer import RandomExplorationAgent
from asd_agent.agents.asd_agent import ASDAgent
from asd_agent.planning.dynamic_replanner import PlanningMode, DynamicReplanner
from asd_agent.probing.probe_selector import ProbeSelector, AblationMode
from asd_agent.probing.llm_provider import MockLLMProvider
from asd_agent.telemetry.run_logger import RunLogger, ExperimentMetadata
from experiments.pilot.evaluator import BenchmarkEvaluator, TrialEvaluationMetrics

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("PilotRunner")

BASE_DIR = Path(__file__).resolve().parent.parent.parent
FORMS_DIR = BASE_DIR / "dynamic_form_bench" / "environments" / "forms"
GT_DIR = BASE_DIR / "dynamic_form_bench" / "ground_truth"
RUNS_DIR = BASE_DIR / "experiments" / "pilot" / "runs"
SUMMARIES_DIR = BASE_DIR / "experiments" / "pilot" / "summaries"
RESULTS_CSV = BASE_DIR / "experiments" / "pilot" / "pilot_results.csv"
SUMMARY_CSV = BASE_DIR / "experiments" / "pilot" / "pilot_summary.csv"

RUNS_DIR.mkdir(parents=True, exist_ok=True)
SUMMARIES_DIR.mkdir(parents=True, exist_ok=True)

# 24 Form IDs
FORM_IDS = [
    "F1_01", "F1_02", "F1_03", "F1_04",
    "F2_01", "F2_02", "F2_03", "F2_04",
    "F3_01", "F3_02", "F3_03", "F3_04",
    "F4_01", "F4_02", "F4_03", "F4_04",
    "F5_01", "F5_02", "F5_03", "F5_04",
    "F6_01", "F6_02", "F6_03", "F6_04",
]


def load_form_meta(form_id: str) -> Dict[str, Any]:
    """Loads form metadata for setup (instruction, profile, file_name)."""
    gt_file = GT_DIR / f"{form_id}.json"
    data = json.loads(gt_file.read_text(encoding="utf-8"))
    return {
        "form_id": data["form_id"],
        "category": data["category"],
        "file_name": data["file_name"],
        "task_instruction": data["task_instruction"],
        "user_profile": data["user_profile"],
    }


def create_agent(
    agent_id: str,
    form_meta: Dict[str, Any],
    seed: int,
    run_logger: RunLogger,
) -> Any:
    """
    Instantiates the requested agent configuration without leaking ground truth.
    Supported agent_id values:
    - B1: ReactiveAgent
    - B3: RandomExplorationAgent
    - ASD: ASDAgent (P2 State-Validated, S0 Full Probing)
    - ASD_P0: ASDAgent with PlanningMode.P0_REACTIVE
    - ASD_P1: ASDAgent with PlanningMode.P1_GRAPH_AWARE
    - ASD_P2: ASDAgent with PlanningMode.P2_STATE_VALIDATED
    - A0: ASDAgent (P0, no probing)
    - A1: RandomExplorationAgent (B3)
    - A3: ASDAgent with AblationMode.S3_NO_RISK_PENALTY
    - A4: ASDAgent with AblationMode.S4_NO_BUDGET_PENALTY
    - A7: ASDAgent with AblationMode.S0_FULL_SELECTION
    """
    user_profile = form_meta["user_profile"]
    task_instruction = form_meta["task_instruction"]
    form_id = form_meta["form_id"]

    if agent_id == "B1":
        from asd_agent.probing.llm_provider import ReactiveBaselineLLMProvider
        return ReactiveAgent(
            user_profile=user_profile,
            task_instruction=task_instruction,
            logger=run_logger,
            llm_provider=ReactiveBaselineLLMProvider(),
            max_steps=35,
        )
    elif agent_id in ("B3", "A1"):
        return RandomExplorationAgent(
            user_profile=user_profile,
            task_instruction=task_instruction,
            logger=run_logger,
            random_seed=seed,
            max_steps=35,
            max_exploration_actions=8,
        )
    elif agent_id in ("ASD", "ASD_P2", "A7"):
        selector = ProbeSelector(logger=run_logger)
        replanner = DynamicReplanner(planning_mode=PlanningMode.P2_STATE_VALIDATED)
        return ASDAgent(
            user_profile=user_profile,
            task_instruction=task_instruction,
            logger=run_logger,
            form_id=form_id,
            probe_selector=selector,
            replanner=replanner,
            planning_mode=PlanningMode.P2_STATE_VALIDATED,
            ablation_mode=AblationMode.S5_FULL,
            max_steps=35,
            max_probes=8,
        )
    elif agent_id == "ASD_P0" or agent_id == "A0":
        replanner = DynamicReplanner(planning_mode=PlanningMode.P0_REACTIVE)
        return ASDAgent(
            user_profile=user_profile,
            task_instruction=task_instruction,
            logger=run_logger,
            form_id=form_id,
            replanner=replanner,
            planning_mode=PlanningMode.P0_REACTIVE,
            max_steps=35,
            max_probes=0,
        )
    elif agent_id == "ASD_P1":
        selector = ProbeSelector(logger=run_logger)
        replanner = DynamicReplanner(planning_mode=PlanningMode.P1_GRAPH_AWARE)
        return ASDAgent(
            user_profile=user_profile,
            task_instruction=task_instruction,
            logger=run_logger,
            form_id=form_id,
            probe_selector=selector,
            replanner=replanner,
            planning_mode=PlanningMode.P1_GRAPH_AWARE,
            ablation_mode=AblationMode.S5_FULL,
            max_steps=35,
            max_probes=8,
        )
    elif agent_id == "A3":
        selector = ProbeSelector(logger=run_logger)
        replanner = DynamicReplanner(planning_mode=PlanningMode.P2_STATE_VALIDATED)
        return ASDAgent(
            user_profile=user_profile,
            task_instruction=task_instruction,
            logger=run_logger,
            form_id=form_id,
            probe_selector=selector,
            replanner=replanner,
            planning_mode=PlanningMode.P2_STATE_VALIDATED,
            ablation_mode=AblationMode.S3_INFO_GAIN_ONLY,
            max_steps=35,
            max_probes=8,
        )
    elif agent_id == "A4":
        selector = ProbeSelector(logger=run_logger)
        replanner = DynamicReplanner(planning_mode=PlanningMode.P2_STATE_VALIDATED)
        return ASDAgent(
            user_profile=user_profile,
            task_instruction=task_instruction,
            logger=run_logger,
            form_id=form_id,
            probe_selector=selector,
            replanner=replanner,
            planning_mode=PlanningMode.P2_STATE_VALIDATED,
            ablation_mode=AblationMode.S4_INFO_GAIN_RISK,
            max_steps=35,
            max_probes=8,
        )
    else:
        raise ValueError(f"Unknown agent_id: {agent_id}")


async def run_single_trial(
    browser: Browser,
    agent_id: str,
    form_id: str,
    seed: int,
    evaluator: BenchmarkEvaluator,
) -> TrialEvaluationMetrics:
    """Runs a single trial with clean page and context reset."""
    form_meta = load_form_meta(form_id)
    html_path = FORMS_DIR / form_meta["file_name"]
    file_url = html_path.as_uri()

    run_id = f"{agent_id}_{form_id}_s{seed}_{int(time.time()*1000)%1000000}"

    metadata = ExperimentMetadata(
        run_id=run_id,
        agent_name=agent_id,
        form_id=form_id,
        task_id=form_id,
        random_seed=seed,
    )
    run_logger = RunLogger(metadata=metadata)

    # Instantiate agent
    agent = create_agent(agent_id, form_meta, seed, run_logger)

    # Clean browser context and page
    context: BrowserContext = await browser.new_context()
    page: Page = await context.new_page()

    success = False
    try:
        await page.goto(file_url, wait_until="load")
        success = await agent.run(page)
    except Exception as e:
        logger.error(f"Error during trial {run_id}: {e}")
        success = False
    finally:
        await page.close()
        await context.close()

    # Extract discovered edges
    discovered_edges: List[Dict[str, Any]] = []
    if hasattr(agent, "graph") and agent.graph is not None:
        for e in agent.graph.edges.values():
            discovered_edges.append({
                "source": e.source,
                "condition_value": e.condition_value,
                "effect": e.effect.value,
                "target": e.target,
                "first_observed_step": e.first_observed_step,
            })

    # Separate steps and invalid actions from logger events
    steps = [e for e in run_logger.events if e.get("event_type") not in ("INVALID_ACTION", "METADATA")]
    invalid_actions = [e for e in run_logger.events if e.get("event_type") == "INVALID_ACTION"]

    # Strict isolation check
    ground_truth_accessed = False
    for step in steps:
        extra = step.get("extra_details", {})
        if extra.get("ground_truth_accessed", False) is True:
            ground_truth_accessed = True

    metrics = evaluator.compute_metrics(
        run_id=run_id,
        agent_id=agent_id,
        form_id=form_id,
        random_seed=seed,
        task_success=success,
        history=steps,
        invalid_actions=invalid_actions,
        discovered_edges=discovered_edges,
        ground_truth_accessed=ground_truth_accessed,
    )

    # Save run record to runs/
    run_file = RUNS_DIR / f"{run_id}.json"
    run_record = {
        "metrics": metrics.model_dump(),
        "history": steps,
        "invalid_actions": invalid_actions,
        "discovered_edges": discovered_edges,
    }
    run_file.write_text(json.dumps(run_record, indent=2), encoding="utf-8")

    return metrics


async def execute_experiment_matrix(
    agent_ids: List[str],
    form_ids: List[str],
    seeds: List[int],
) -> List[TrialEvaluationMetrics]:
    """Executes the full experimental matrix across forms, agents, and seeds."""
    evaluator = BenchmarkEvaluator()
    results: List[TrialEvaluationMetrics] = []

    total_trials = len(agent_ids) * len(form_ids) * len(seeds)
    logger.info(f"Starting pilot evaluation: {len(agent_ids)} agents x {len(form_ids)} forms x {len(seeds)} seeds = {total_trials} total trials.")

    start_time = time.time()
    completed = 0

    sem = asyncio.Semaphore(4)

    async def _worker(agent_id: str, form_id: str, seed: int):
        nonlocal completed
        async with sem:
            m = await run_single_trial(browser, agent_id, form_id, seed, evaluator)
            results.append(m)
            completed += 1
            if completed % 10 == 0 or completed == total_trials:
                elapsed = time.time() - start_time
                rate = completed / max(0.1, elapsed)
                logger.info(f"Progress: {completed}/{total_trials} trials ({completed/total_trials*100:.1f}%) in {elapsed:.1f}s ({rate:.1f} trials/s)")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        try:
            tasks = [
                _worker(aid, fid, s)
                for s in seeds
                for fid in form_ids
                for aid in agent_ids
            ]
            await asyncio.gather(*tasks)
        finally:
            await browser.close()

    return results


def export_results(results: List[TrialEvaluationMetrics]) -> None:
    """Exports pilot_results.csv and pilot_summary.csv."""
    # 1. Export pilot_results.csv
    if not results:
        return

    fieldnames = list(results[0].model_dump().keys())
    with open(RESULTS_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in results:
            writer.writerow(r.model_dump())
    logger.info(f"Exported {len(results)} trial rows to {RESULTS_CSV}")

    # 2. Export pilot_summary.csv grouped by (agent_id, category)
    from collections import defaultdict
    import numpy as np

    groups = defaultdict(list)
    for r in results:
        groups[(r.agent_id, r.category)].append(r)
        groups[(r.agent_id, "OVERALL")].append(r)

    summary_rows = []
    for (agent_id, cat), group in sorted(groups.items()):
        n = len(group)
        tsr = sum(1 for x in group if x.task_success) / n
        prec = float(np.mean([x.dependency_precision for x in group]))
        rec = float(np.mean([x.dependency_recall for x in group]))
        f1 = float(np.mean([x.dependency_f1 for x in group]))
        iar = float(np.mean([x.invalid_action_rate for x in group]))
        backtrack = float(np.mean([x.backtracking_count for x in group]))
        probe_cost = float(np.mean([x.probe_cost for x in group]))
        steps = float(np.mean([x.completion_steps for x in group]))
        pfdr = float(np.mean([x.pre_failure_discovery_rate for x in group]))

        summary_rows.append({
            "agent_id": agent_id,
            "category": cat,
            "n_trials": n,
            "tsr": round(tsr, 4),
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
            "iar": round(iar, 4),
            "backtracking": round(backtrack, 4),
            "probe_cost": round(probe_cost, 4),
            "steps": round(steps, 4),
            "pfdr": round(pfdr, 4),
        })

    sum_fieldnames = ["agent_id", "category", "n_trials", "tsr", "precision", "recall", "f1", "iar", "backtracking", "probe_cost", "steps", "pfdr"]
    with open(SUMMARY_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=sum_fieldnames)
        writer.writeheader()
        for s in summary_rows:
            writer.writerow(s)
    logger.info(f"Exported {len(summary_rows)} summary rows to {SUMMARY_CSV}")


if __name__ == "__main__":
    # Command line runner
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true", help="Run quick 4-form smoke test")
    parser.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3], help="Random seeds")
    args = parser.parse_args()

    if args.smoke:
        smoke_forms = ["F1_01", "F2_01", "F4_01", "F6_01"]
        agents = ["B1", "B3", "ASD"]
        res = asyncio.run(execute_experiment_matrix(agents, smoke_forms, [1]))
        export_results(res)
    else:
        # Full benchmark: 3 core agents x 24 forms x 3 seeds = 216 runs
        # plus diagnostic and ablation variants on seed 1:
        # P0, P1, A3, A4 (4 variants x 24 forms x 1 seed = 96 runs)
        core_agents = ["B1", "B3", "ASD"]
        res_core = asyncio.run(execute_experiment_matrix(core_agents, FORM_IDS, args.seeds))

        diag_agents = ["ASD_P0", "ASD_P1", "A3", "A4"]
        res_diag = asyncio.run(execute_experiment_matrix(diag_agents, FORM_IDS, [1]))

        all_results = res_core + res_diag
        export_results(all_results)

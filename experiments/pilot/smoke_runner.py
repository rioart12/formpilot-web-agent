"""
Phase 11.5: Mechanism-Necessity Smoke Experiment Runner
Evaluates 5 distinct mechanism variants on the 6 Repaired Benchmark Forms (D1_01 - D6_01):
1. NoProbe: Pure reactive execution from user profile (no probing, no graph).
2. RandomProbe: Safe random probing with verified restoration, but no behavioral graph.
3. SemanticProbe: Proposes actions from LLM semantic prior alone without empirical graph validation.
4. EffectProbe: Empirical state-delta discovery without LLM prior guidance (uniform safe probing).
5. FullASD: Semantic hypotheses + risk-aware probe scoring + empirical state delta + behavioral graph + dynamic replanning.

Enforces:
- Clean browser context per run.
- Zero ground truth leakage.
- Strict state restoration during probing.
- Standardized completion detection.
"""

import asyncio
import json
import logging
import sys
import time
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

BASE_DIR = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(BASE_DIR))

from playwright.async_api import async_playwright, Page

from asd_agent.state.models import Action, FormObservation
from asd_agent.agents.reactive_agent import ReactiveAgent
from asd_agent.agents.random_explorer import RandomExplorationAgent
from asd_agent.agents.asd_agent import ASDAgent
from asd_agent.planning.dynamic_replanner import PlanningMode, DynamicReplanner
from asd_agent.probing.probe_selector import ProbeSelector, AblationMode
from asd_agent.probing.llm_provider import ReactiveBaselineLLMProvider, MockLLMProvider
from asd_agent.telemetry.run_logger import RunLogger, ExperimentMetadata
from asd_agent.observation.state_extractor import StateExtractor
from experiments.pilot.evaluator import BenchmarkEvaluator, FormGroundTruth, DependencyGroundTruth

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("SmokeRunner")

BASE_DIR = Path(__file__).resolve().parent.parent.parent
FORMS_DIR = BASE_DIR / "dynamic_form_bench" / "environments" / "forms" / "repaired"
GT_DIR = BASE_DIR / "dynamic_form_bench" / "ground_truth_repaired"
SMOKE_RUNS_DIR = BASE_DIR / "experiments" / "pilot" / "smoke_runs"
SMOKE_RUNS_DIR.mkdir(parents=True, exist_ok=True)

REPAIRED_FORM_IDS = ["D1_01", "D2_01", "D3_01", "D4_01", "D5_01", "D6_01"]
MECHANISM_VARIANTS = ["NoProbe", "RandomProbe", "SemanticProbe", "EffectProbe", "FullASD"]


def load_repaired_meta(form_id: str) -> Dict[str, Any]:
    gt_file = GT_DIR / f"{form_id}.json"
    data = json.loads(gt_file.read_text(encoding="utf-8"))
    return {
        "form_id": data["form_id"],
        "category": data["category"],
        "subclass": data["subclass"],
        "file_name": data["file_name"],
        "task_instruction": data["task_instruction"],
        "user_profile": data["user_profile"],
        "dependencies": data["dependencies"],
    }


def create_smoke_agent(variant: str, form_meta: Dict[str, Any], run_logger: RunLogger) -> Any:
    user_profile = form_meta["user_profile"]
    task_instruction = form_meta["task_instruction"]
    form_id = form_meta["form_id"]

    if variant == "NoProbe":
        # Pure reactive execution (no discovery, no graph)
        replanner = DynamicReplanner(planning_mode=PlanningMode.P0_REACTIVE)
        return ASDAgent(
            user_profile=user_profile,
            task_instruction=task_instruction,
            logger=run_logger,
            form_id=form_id,
            replanner=replanner,
            planning_mode=PlanningMode.P0_REACTIVE,
            max_steps=20,
            max_probes=0,
        )
    elif variant == "RandomProbe":
        # Random exploration with state restoration, but no behavioral graph
        return RandomExplorationAgent(
            user_profile=user_profile,
            task_instruction=task_instruction,
            logger=run_logger,
            random_seed=42,
            max_steps=20,
            max_exploration_actions=6,
        )
    elif variant == "SemanticProbe":
        # Relies on semantic prior hypotheses without empirical graph confirmation
        selector = ProbeSelector(logger=run_logger)
        replanner = DynamicReplanner(planning_mode=PlanningMode.P0_REACTIVE)
        return ASDAgent(
            user_profile=user_profile,
            task_instruction=task_instruction,
            logger=run_logger,
            form_id=form_id,
            probe_selector=selector,
            replanner=replanner,
            planning_mode=PlanningMode.P0_REACTIVE,
            max_steps=20,
            max_probes=0,
        )
    elif variant == "EffectProbe":
        # Probes safe candidates uniformly without LLM guidance, builds empirical graph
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
            max_steps=20,
            max_probes=6,
        )
    elif variant == "FullASD":
        # Full closed-loop: Semantic prior + risk-aware probing + empirical graph + replanning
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
            max_steps=20,
            max_probes=6,
        )
    else:
        raise ValueError(f"Unknown variant: {variant}")


async def run_single_smoke_trial(
    variant: str,
    form_id: str,
    browser: Any,
) -> Dict[str, Any]:
    form_meta = load_repaired_meta(form_id)
    html_file = FORMS_DIR / form_meta["file_name"]
    file_uri = f"file:///{html_file.as_posix()}"

    run_id = f"SMOKE_{variant}_{form_id}_{int(time.time()*1000)%1000000}"
    metadata = ExperimentMetadata(
        run_id=run_id,
        form_id=form_id,
        task_id=f"TASK_{form_id}",
        agent_name=variant,
        form_category=form_meta["category"],
        agent_id=variant,
        random_seed=42,
    )
    run_logger = RunLogger(metadata=metadata, log_dir=SMOKE_RUNS_DIR)
    agent = create_smoke_agent(variant, form_meta, run_logger)

    context = await browser.new_context()
    page = await context.new_page()

    try:
        await page.goto(file_uri)
        # Execute agent
        success = await agent.run(page)

        # Extract final observation
        final_obs = await StateExtractor.extract_observation(page)
        task_complete = agent.is_task_complete(final_obs) or success

        # Evaluate discovered edges against ground truth
        discovered_edges = []
        if hasattr(agent, "graph"):
            for edge in agent.graph.get_confirmed_edges():
                if edge.evidence_history:
                    act = edge.evidence_history[0].action
                    eff_str = edge.effect.value if hasattr(edge.effect, "value") else str(edge.effect)
                    discovered_edges.append({
                        "source": act.target,
                        "condition_value": str(act.value),
                        "effect": eff_str,
                        "target": edge.target,
                    })

        gt_obj = FormGroundTruth(
            form_id=form_meta["form_id"],
            category=form_meta["category"],
            file_name=form_meta["file_name"],
            title=form_meta.get("title", ""),
            task_instruction=form_meta["task_instruction"],
            user_profile=form_meta["user_profile"],
            dependencies=[
                DependencyGroundTruth(
                    source=d["source"],
                    condition_value=str(d.get("condition_value", "")),
                    effect=d["effect"],
                    target=d["target"],
                )
                for d in form_meta["dependencies"]
            ],
        )
        evaluator = BenchmarkEvaluator(ground_truth_dir=GT_DIR)
        prec, rec, f1, tp, fp, fn = evaluator.evaluate_dependencies(discovered_edges, gt_obj)

        probe_cost = getattr(agent, "probe_count", 0)
        completion_steps = agent.step_count

        res = {
            "run_id": run_id,
            "variant": variant,
            "form_id": form_id,
            "subclass": form_meta["subclass"],
            "task_success": task_complete,
            "completion_steps": completion_steps,
            "probe_cost": probe_cost,
            "precision": prec,
            "recall": rec,
            "f1": f1,
            "discovered_edges_count": len(discovered_edges),
        }

        # Save run JSON
        run_data = {
            "metrics": res,
            "history": run_logger.events,
            "invalid_actions": run_logger.counts["invalid_actions"],
            "discovered_edges": discovered_edges,
        }
        (SMOKE_RUNS_DIR / f"{run_id}.json").write_text(json.dumps(run_data, indent=2), encoding="utf-8")
        return res

    finally:
        await context.close()


async def main():
    logger.info("Starting Phase 11.5 Smoke Experiment across 6 Repaired Forms...")
    results = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)

        for fid in REPAIRED_FORM_IDS:
            for var in MECHANISM_VARIANTS:
                logger.info(f"Running Form={fid}, Variant={var}...")
                trial_res = await run_single_smoke_trial(var, fid, browser)
                results.append(trial_res)
                logger.info(
                    f"Result: Form={fid} | Variant={var:<13} | Success={trial_res['task_success']} "
                    f"| Steps={trial_res['completion_steps']} | Probes={trial_res['probe_cost']} | F1={trial_res['f1']:.3f}"
                )

        await browser.close()

    # Summarize results
    print("\n" + "=" * 80)
    print("PHASE 11.5 SMOKE EXPERIMENT SUMMARY (D1_01 - D6_01)")
    print("=" * 80)
    print(f"{'Variant':<15} | {'TSR (%)':<10} | {'Avg Steps':<12} | {'Avg Probes':<12} | {'Discovery F1':<12}")
    print("-" * 80)

    from collections import defaultdict
    by_var = defaultdict(list)
    for r in results:
        by_var[r["variant"]].append(r)

    for var in MECHANISM_VARIANTS:
        v_runs = by_var[var]
        n = len(v_runs)
        succ = sum(1 for r in v_runs if r["task_success"])
        tsr = (succ / n) * 100
        avg_steps = sum(r["completion_steps"] for r in v_runs) / n
        avg_probes = sum(r["probe_cost"] for r in v_runs) / n
        avg_f1 = sum(r["f1"] for r in v_runs) / n
        print(f"{var:<15} | {tsr:>6.1f}%    | {avg_steps:>10.1f} | {avg_probes:>10.1f} | {avg_f1:>10.3f}")

    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(main())

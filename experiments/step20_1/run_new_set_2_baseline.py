"""
Evaluates NEW_SET_2 against the unhardened Step 20 baseline system.
Saves results to experiments/step20_1/new_set_2_baseline_results.json and .md.
"""

import asyncio
import json
import logging
import os
import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from agent.harness.new_set_2 import get_new_set_2_scenarios
from agent.harness.evaluator import HarnessEvaluator
from agent.harness.runner import HarnessRunner
from agent.harness.adapters.local import LocalRealAdapter
from agent.harness.reporter import HarnessReporter

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("PCA.Step20_1.NewSet2Baseline")


async def run_baseline_new_set_2() -> None:
    scenarios = get_new_set_2_scenarios()
    logger.info("Running NEW_SET_2 Baseline evaluation on %d scenarios...", len(scenarios))

    evaluator = HarnessEvaluator()
    adapter = LocalRealAdapter()
    runner = HarnessRunner(adapter=adapter, evaluator=evaluator)

    suite_out = await runner.run_suite(scenarios)

    out_dir = Path("experiments/step20_1")
    out_dir.mkdir(parents=True, exist_ok=True)
    reporter = HarnessReporter(output_dir=out_dir)

    reporter.save_run_results(suite_out, file_suffix="_new_set_2_baseline")

    logger.info(
        "NEW_SET_2 Baseline Complete: %d Passed, %d Blocked, %d Failed (Reliability: %.2f%%)",
        suite_out["summary"]["passed"],
        suite_out["summary"]["blocked_safety_clarify"],
        suite_out["summary"]["failed"],
        suite_out["summary"]["success_rate_pct"],
    )


if __name__ == "__main__":
    asyncio.run(run_baseline_new_set_2())

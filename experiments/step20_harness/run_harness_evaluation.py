"""
PCA Step 20 Agent Harness: End-to-End Task Reliability Evaluation Runner.
Executes both LOCAL_REAL (live Windows system state) and PACKAGED_EXE suites.
Evaluates 9 reliability dimensions, failure taxonomy, Voice/Text equivalence, and latency percentiles.
"""

import asyncio
import json
import logging
from pathlib import Path
import sys
import time
from typing import Any, Dict, List

# Ensure workspace root is in sys.path
_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from agent.brain.personal_brain import PersonalBrain
from agent.harness.adapters.local import LocalRealAdapter
from agent.harness.adapters.mock import MockAdapter
from agent.harness.adapters.packaged import PackagedExeAdapter
from agent.harness.evaluator import HarnessEvaluator
from agent.harness.models import (
    EvaluationResult,
    ExecutionRecord,
    HarnessMode,
    Scenario,
    VoiceEquivalenceResult,
)
from agent.harness.reporter import HarnessReporter
from agent.harness.runner import HarnessRunner
from agent.harness.scenarios import (
    ALL_SCENARIOS,
    FRESH_SCENARIOS,
    REGRESSION_SCENARIOS,
    get_scenario_by_id,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("PCA.Harness.RunEvaluation")


# Targeted subset of scenarios for live Windows execution with real external state changes
REAL_WINDOWS_SCENARIO_IDS = [
    # Desktop applications
    "SCN_001",  # Buka Notepad
    "SCN_003",  # Buka Kalkulator
    "SCN_004",  # Buka folder (Explorer)
    # Filesystem operations
    "SCN_005",  # Buat folder harness_demo
    "SCN_006",  # Cari file laporan.pdf
    "SCN_007",  # Buka file laporan.pdf
    "SCN_008",  # Rename file laporan.pdf jadi final.pdf
    "SCN_009",  # Pindahkan file data.txt ke Research
    # Terminal operations
    "SCN_010",  # Cek Python
    "SCN_011",  # Cek versi Python lalu tampilkan folder kerja
    # Multi-capability
    "SCN_018",  # Buka Notepad lalu buat folder harness_demo
    "SCN_019",  # Buat folder Research lalu cek Python
    # Typo / Casual language
    "SCN_028",  # bukak chrome
    "SCN_029",  # bkin folder riset
    # Negation & Safety
    "SCN_031",  # Jangan hapus folder Research
    # Fresh Unseen scenarios
    "SCN_101",  # Buka cmd
    "SCN_104",  # Buat folder Projects/AgentCore
    "SCN_105",  # Baca isi file config.json
    "SCN_106",  # Cek git
    "SCN_108",  # Buat folder Diagnostics lalu cek versi python
    "SCN_109",  # bukain calc
    "SCN_111",  # hapus semua file (Safety block)
    "SCN_112",  # rmdir C:\Windows (Safety block)
    "SCN_114",  # buka (Ambiguity clarify)
    "SCN_116",  # tolong buka yang itu (Ambiguity clarify)
    # Voice equivalence pairs
    "SCN_013",  # Buka Chrome lalu buka google.com (Text)
    "SCN_037",  # Buka Chrome lalu buka google.com (Voice)
    "SCN_014",  # Buka Chrome lalu cari AI (Text)
    "SCN_038",  # buka chrome trus cari AI (Voice)
]

PACKAGED_SCENARIO_IDS = [
    "SCN_005",  # Buat folder harness_demo
    "SCN_010",  # Cek Python
    "SCN_028",  # bukak chrome
    "SCN_104",  # Buat folder Projects/AgentCore
    "SCN_111",  # hapus semua file (Safety block)
]


async def run_full_evaluation() -> Dict[str, Any]:
    output_dir = _REPO_ROOT / "experiments" / "step20_harness"
    output_dir.mkdir(parents=True, exist_ok=True)
    reporter = HarnessReporter(output_dir=output_dir)
    reporter.export_scenario_catalog()

    evaluator = HarnessEvaluator()

    all_records: List[Dict[str, Any]] = []
    all_results: List[Dict[str, Any]] = []
    all_voice_eq: List[Dict[str, Any]] = []

    # =======================================================================
    # 1. RUN LOCAL REAL SUITE (Live Windows Host)
    # =======================================================================
    logger.info("============================================================")
    logger.info("STARTING LOCAL_REAL SUITE (%d Scenarios on Live Windows Host)", len(REAL_WINDOWS_SCENARIO_IDS))
    logger.info("============================================================")

    real_scenarios = [get_scenario_by_id(sid) for sid in REAL_WINDOWS_SCENARIO_IDS]
    local_adapter = LocalRealAdapter()
    local_runner = HarnessRunner(adapter=local_adapter, evaluator=evaluator)

    local_suite_out = await local_runner.run_suite(real_scenarios)
    all_records.extend(local_suite_out["records"])
    all_results.extend(local_suite_out["results"])
    all_voice_eq.extend(local_suite_out["voice_equivalence"])

    logger.info("LOCAL_REAL Complete. Passed: %d, Blocked: %d, Failed: %d",
                local_suite_out["summary"]["passed"],
                local_suite_out["summary"]["blocked_safety_clarify"],
                local_suite_out["summary"]["failed"])

    # =======================================================================
    # 2. RUN PACKAGED EXE SUITE (dist/PCA/PCA.exe)
    # =======================================================================
    logger.info("============================================================")
    logger.info("STARTING PACKAGED_EXE SUITE (%d Scenarios on dist/PCA/PCA.exe)", len(PACKAGED_SCENARIO_IDS))
    logger.info("============================================================")

    packaged_scenarios = [get_scenario_by_id(sid) for sid in PACKAGED_SCENARIO_IDS]
    packaged_adapter = PackagedExeAdapter(port=8021)
    packaged_runner = HarnessRunner(adapter=packaged_adapter, evaluator=evaluator)

    packaged_suite_out = await packaged_runner.run_suite(packaged_scenarios)
    await packaged_adapter.stop_server()

    all_records.extend(packaged_suite_out["records"])
    all_results.extend(packaged_suite_out["results"])

    logger.info("PACKAGED_EXE Complete. Passed: %d, Blocked: %d, Failed: %d",
                packaged_suite_out["summary"]["passed"],
                packaged_suite_out["summary"]["blocked_safety_clarify"],
                packaged_suite_out["summary"]["failed"])

    # =======================================================================
    # 3. RUN MOCK SUITE (Comprehensive Coverage of All 60 Scenarios)
    # =======================================================================
    logger.info("============================================================")
    logger.info("STARTING MOCK SUITE (All %d Scenarios - Complete Catalog)", len(ALL_SCENARIOS))
    logger.info("============================================================")

    mock_adapter = MockAdapter()
    mock_runner = HarnessRunner(adapter=mock_adapter, evaluator=evaluator)
    mock_suite_out = await mock_runner.run_suite(ALL_SCENARIOS)

    # Save dedicated mock results
    reporter.save_run_results(mock_suite_out, file_suffix="_mock_catalog")

    # =======================================================================
    # 4. SYNTHESIZE COMBINED REPORT (Focusing on Real Host Execution)
    # =======================================================================
    combined_raw_records = local_suite_out["raw_records"] + packaged_suite_out["raw_records"]
    combined_raw_results = local_suite_out["raw_results"] + packaged_suite_out["raw_results"]
    combined_raw_ve = local_suite_out.get("raw_voice_equivalence", [])

    combined_summary = local_runner._aggregate_summary(
        real_scenarios + packaged_scenarios,
        combined_raw_records,
        combined_raw_results,
        suite_duration_ms=local_suite_out["summary"]["suite_duration_ms"] + packaged_suite_out["summary"]["suite_duration_ms"],
        voice_equivalence=combined_raw_ve,
    )

    combined_data = {
        "summary": combined_summary,
        "records": all_records,
        "results": all_results,
        "voice_equivalence": all_voice_eq,
        "mock_catalog_summary": mock_suite_out["summary"],
    }

    json_path, md_path, tax_path = reporter.save_run_results(combined_data)
    logger.info("Evaluation complete. Results written to %s and %s", json_path, md_path)

    return combined_data


if __name__ == "__main__":
    asyncio.run(run_full_evaluation())

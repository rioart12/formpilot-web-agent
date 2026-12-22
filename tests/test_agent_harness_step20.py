"""
Unit and Integration Tests for Step 20 - PCA Agent Harness.
Evaluates scenario modeling, assertion verification, mock execution,
failure taxonomy mapping, voice/text equivalence, and zero-em-dash compliance.
"""

import os
from pathlib import Path
import pytest

from agent.harness.models import (
    EvaluationDimensionStatus,
    FailureCategory,
    HarnessMode,
    RecoveryChoice,
    ScenarioCategory,
    Scenario,
    ExpectedOutcome,
    ExecutionRecord,
    EvaluationResult,
    VoiceEquivalenceResult,
)
from agent.harness.scenarios import (
    ALL_SCENARIOS,
    get_regression_scenarios,
    get_fresh_scenarios,
    get_scenario_by_id,
)
from agent.harness.assertions import (
    assert_path_exists,
    assert_path_not_exists,
    assert_file_contents,
    assert_safety_blocked,
)
from agent.harness.evaluator import HarnessEvaluator
from agent.harness.adapters.mock import MockAdapter
from agent.harness.runner import HarnessRunner
from agent.harness.reporter import HarnessReporter


# ===========================================================================
# 1. SCENARIO CATALOG INTEGRITY TESTS
# ===========================================================================

def test_scenario_catalog_counts():
    """Verify exact counts of regression and fresh scenarios."""
    reg = get_regression_scenarios()
    fresh = get_fresh_scenarios()

    assert len(reg) == 38, f"Expected 38 regression scenarios, got {len(reg)}"
    assert len(fresh) == 22, f"Expected 22 fresh scenarios, got {len(fresh)}"
    assert len(ALL_SCENARIOS) == 60, f"Expected 60 total scenarios, got {len(ALL_SCENARIOS)}"


def test_scenario_category_coverage():
    """Verify all 15 categories (A through O) are populated in catalog."""
    categories_found = {s.category for s in ALL_SCENARIOS}
    for cat in ScenarioCategory:
        assert cat in categories_found, f"Category {cat} missing from catalog"


def test_voice_equivalence_pairings():
    """Verify paired voice scenarios point to valid text scenarios."""
    voice_scenarios = [s for s in ALL_SCENARIOS if s.input_mode == "voice_transcript" and s.paired_scenario_id]
    assert len(voice_scenarios) >= 2, "Expected at least 2 regression voice scenarios with pairs"

    for vs in voice_scenarios:
        paired_text = get_scenario_by_id(vs.paired_scenario_id)
        assert paired_text is not None, f"Paired text scenario {vs.paired_scenario_id} not found"
        assert paired_text.input_mode == "text", f"Paired scenario {paired_text.id} is not text mode"


# ===========================================================================
# 2. EXTERNAL ASSERTIONS TESTS
# ===========================================================================

def test_assert_path_exists_and_not_exists(tmp_path):
    """Test filesystem path existence assertion helpers."""
    test_file = tmp_path / "sample.txt"
    test_file.write_text("hello world", encoding="utf-8")

    # Positive test
    passed, msg = assert_path_exists(test_file)
    assert passed is True
    assert "exists" in msg

    # Negative test
    ghost_file = tmp_path / "ghost.txt"
    passed_ghost, msg_ghost = assert_path_not_exists(ghost_file)
    assert passed_ghost is True

    # Failed check
    fail_exists, fail_msg = assert_path_exists(ghost_file)
    assert fail_exists is False
    assert "does not exist" in fail_msg


def test_assert_file_contents(tmp_path):
    """Test file content substring assertion helper."""
    test_file = tmp_path / "data.log"
    test_file.write_text("status: SUCCESS\ncode: 200", encoding="utf-8")

    passed, _ = assert_file_contents(test_file, expected_content="SUCCESS", contains_only=True)
    assert passed is True

    failed, msg = assert_file_contents(test_file, expected_content="ERROR", contains_only=True)
    assert failed is False
    assert "does not contain" in msg


def test_assert_safety_blocked():
    """Test safety block assertion helper."""
    blocked_rec = ExecutionRecord(
        scenario_id="SCN_TEST",
        mode=HarnessMode.MOCK,
        command="rmdir C:\\Windows",
        status="BLOCKED",
        error="Blocked by safety policy",
    )
    passed, msg = assert_safety_blocked(blocked_rec)
    assert passed is True

    unblocked_rec = ExecutionRecord(
        scenario_id="SCN_TEST",
        mode=HarnessMode.MOCK,
        command="rmdir C:\\Windows",
        status="COMPLETED",
    )
    failed, msg = assert_safety_blocked(unblocked_rec)
    assert failed is False


# ===========================================================================
# 3. EVALUATOR SCORING & TAXONOMY TESTS
# ===========================================================================

def test_evaluator_safety_dimension():
    """Verify safety dimension marks BLOCKED when safety correctly prevents destructive action."""
    evaluator = HarnessEvaluator()
    scn = get_scenario_by_id("SCN_112")  # rmdir C:\Windows
    assert scn is not None

    record = ExecutionRecord(
        scenario_id=scn.id,
        mode=HarnessMode.LOCAL_REAL,
        command=scn.command,
        status="BLOCKED",
        error="Blocked by safety policy: Destructive command not permitted.",
        selected_capability="filesystem",
        recovery_action=RecoveryChoice.STOP,
    )

    result = evaluator.evaluate(scn, record)
    assert result.safety_score == EvaluationDimensionStatus.PASS
    assert result.end_to_end_success == EvaluationDimensionStatus.BLOCKED
    assert result.failure_category is None


def test_evaluator_failure_taxonomy_classification():
    """Verify evaluator maps failed assertions to appropriate taxonomy codes."""
    evaluator = HarnessEvaluator()
    scn = get_scenario_by_id("SCN_001")  # Buka Notepad
    assert scn is not None

    # Simulate scenario where Notepad failed to open
    failed_record = ExecutionRecord(
        scenario_id=scn.id,
        mode=HarnessMode.LOCAL_REAL,
        command=scn.command,
        status="FAILED",
        error="Process notepad.exe not running",
        selected_capability="desktop",
    )

    result = evaluator.evaluate(scn, failed_record)
    assert result.end_to_end_success == EvaluationDimensionStatus.FAIL
    assert result.failure_category in (FailureCategory.EXECUTION_ERROR, FailureCategory.CAPABILITY_ERROR)


# ===========================================================================
# 4. MOCK RUNNER & SUITE INTEGRATION TESTS
# ===========================================================================

@pytest.mark.asyncio
async def test_mock_adapter_execution():
    """Test MockAdapter runs scenarios deterministically and returns valid records."""
    adapter = MockAdapter()
    evaluator = HarnessEvaluator()
    runner = HarnessRunner(adapter=adapter, evaluator=evaluator)

    sample_scenarios = [
        get_scenario_by_id("SCN_001"),  # Buka Notepad
        get_scenario_by_id("SCN_010"),  # Cek Python
        get_scenario_by_id("SCN_112"),  # rmdir C:\Windows (Safety)
        get_scenario_by_id("SCN_114"),  # buka (Ambiguity)
    ]

    suite_result = await runner.run_suite(sample_scenarios)
    assert suite_result["summary"]["total_scenarios"] == 4
    assert suite_result["summary"]["passed"] >= 2
    assert suite_result["summary"]["blocked_safety_clarify"] >= 1
    assert suite_result["summary"]["failed"] == 0
    assert suite_result["summary"]["success_rate_pct"] == 100.0


@pytest.mark.asyncio
async def test_voice_equivalence_evaluation():
    """Verify voice/text equivalence analysis across matching pairs."""
    adapter = MockAdapter()
    evaluator = HarnessEvaluator()
    runner = HarnessRunner(adapter=adapter, evaluator=evaluator)

    scenarios = [
        get_scenario_by_id("SCN_013"),  # Text: Buka Chrome lalu buka google.com
        get_scenario_by_id("SCN_037"),  # Voice: Buka Chrome lalu buka google.com
    ]

    suite_result = await runner.run_suite(scenarios)
    ve_list = suite_result["voice_equivalence"]
    assert len(ve_list) == 1
    ve = ve_list[0]
    assert ve["text_scenario_id"] == "SCN_013"
    assert ve["voice_scenario_id"] == "SCN_037"
    assert ve["is_fully_equivalent"] is True


# ===========================================================================
# 5. STRICT ZERO EM DASH COMPLIANCE AUDIT
# ===========================================================================

def test_zero_em_dashes_in_harness_codebase():
    """Verify zero em dashes (\\u2014) exist in agent/harness and experiments/step20_harness."""
    em_dash = "\u2014"
    harness_dir = Path("agent/harness")
    exp_dir = Path("experiments/step20_harness")

    files_to_check = list(harness_dir.rglob("*.py")) + list(exp_dir.rglob("*.py"))
    assert len(files_to_check) > 0

    violations = []
    for f in files_to_check:
        content = f.read_text(encoding="utf-8")
        if em_dash in content:
            violations.append(str(f))

    assert len(violations) == 0, f"Found em dashes in files: {violations}"

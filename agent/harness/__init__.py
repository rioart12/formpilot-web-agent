"""
PCA Agent Harness: Real-World Behavior Evaluation and End-to-End Task Reliability.
"""

from .adapters import LocalRealAdapter, MockAdapter, PackagedExeAdapter
from .assertions import (
    assert_browser_running,
    assert_file_contents,
    assert_path_exists,
    assert_path_moved,
    assert_path_not_exists,
    assert_process_running,
    assert_safety_blocked,
    assert_selected_profile,
    assert_stdout_contains,
)
from .evaluator import HarnessEvaluator
from .models import (
    EvaluationDimensionStatus,
    EvaluationResult,
    ExecutionRecord,
    ExpectedOutcome,
    FailureCategory,
    HarnessMode,
    LLMUsageMode,
    RecoveryChoice,
    Scenario,
    ScenarioCategory,
    VoiceEquivalenceResult,
)
from .reporter import HarnessReporter
from .runner import HarnessRunner
from .scenarios import (
    ALL_SCENARIOS,
    FRESH_SCENARIOS,
    REGRESSION_SCENARIOS,
    get_fresh_scenarios,
    get_regression_scenarios,
    get_scenario_by_id,
    get_scenarios_by_category,
)

__all__ = [
    "ALL_SCENARIOS",
    "EvaluationDimensionStatus",
    "EvaluationResult",
    "ExecutionRecord",
    "ExpectedOutcome",
    "FRESH_SCENARIOS",
    "FailureCategory",
    "HarnessEvaluator",
    "HarnessMode",
    "HarnessReporter",
    "HarnessRunner",
    "LLMUsageMode",
    "LocalRealAdapter",
    "MockAdapter",
    "PackagedExeAdapter",
    "REGRESSION_SCENARIOS",
    "RecoveryChoice",
    "Scenario",
    "ScenarioCategory",
    "VoiceEquivalenceResult",
    "assert_browser_running",
    "assert_file_contents",
    "assert_path_exists",
    "assert_path_moved",
    "assert_path_not_exists",
    "assert_process_running",
    "assert_safety_blocked",
    "assert_selected_profile",
    "assert_stdout_contains",
    "get_fresh_scenarios",
    "get_regression_scenarios",
    "get_scenario_by_id",
    "get_scenarios_by_category",
]

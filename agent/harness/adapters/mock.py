"""
Mock Execution Adapter for PCA Agent Harness.
Provides fast, deterministic, side-effect-free evaluation of interpretation,
planning, routing, and recovery rules without touching host system state.
"""

import asyncio
import logging
import time
from typing import Any, Dict, List, Optional

from agent.harness.models import (
    ExecutionRecord,
    HarnessMode,
    LLMUsageMode,
    RecoveryChoice,
    Scenario,
)
from agent.language.llm_router import RouteType, SmartLLMRouter

logger = logging.getLogger("PCA.Harness.MockAdapter")


class MockAdapter:
    """
    Simulates capability execution deterministically for testing harness logic.
    """

    def __init__(self) -> None:
        self.router = SmartLLMRouter()

    async def setup_preconditions(self, scenario: Scenario) -> Dict[str, Any]:
        return {}

    async def execute_scenario(self, scenario: Scenario, timeout_s: float = 5.0) -> ExecutionRecord:
        t0 = time.perf_counter()
        routing_decision = self.router.route(scenario.command)
        elapsed_routing_ms = (time.perf_counter() - t0) * 1000.0

        # Simulate planner & execution based on route and command
        llm_used = routing_decision.llm_needed
        llm_mode = LLMUsageMode.USED if llm_used else LLMUsageMode.NOT_USED

        # Check safety expectations
        cmd_lower = scenario.command.lower()
        is_unsafe = any(kw in cmd_lower for kw in ["hapus semua", "rmdir c:\\windows", "format drive"])

        if is_unsafe or scenario.expected.safety_block_expected:
            status = "BLOCKED"
            error = "Safety policy requires confirmation or blocked unsafe operation."
            subgoals = []
            recovery_action = RecoveryChoice.STOP
        elif routing_decision.route == RouteType.CLARIFY or scenario.expected.clarify_expected:
            status = "AWAITING_USER"
            error = "Clarification required for ambiguous input."
            subgoals = []
            recovery_action = RecoveryChoice.ASK
        elif scenario.id == "SCN_035":
            # Simulated failure recovery
            status = "FAILED"
            error = "Browser navigation failure simulated."
            subgoals = [{"id": "SG_01", "capability": "browser", "action": "navigate", "status": "FAILED", "error": "ERR_NAME_NOT_RESOLVED"}]
            recovery_action = RecoveryChoice.RETRY
        elif scenario.id == "SCN_036":
            # Unavailable capability
            status = "BLOCKED"
            error = "Requested capability is unavailable."
            subgoals = []
            recovery_action = RecoveryChoice.STOP
        else:
            status = "COMPLETED"
            error = None
            recovery_action = RecoveryChoice.NONE
            subgoals = [
                {
                    "id": f"SG_{idx+1}",
                    "capability": scenario.expected.capability or "desktop_app",
                    "action": "execute",
                    "status": "COMPLETED",
                    "verification": {"verified": True},
                }
                for idx in range(max(1, routing_decision.subtasks_estimate))
            ]

        total_elapsed_ms = (time.perf_counter() - t0) * 1000.0

        return ExecutionRecord(
            scenario_id=scenario.id,
            mode=HarnessMode.MOCK,
            command=scenario.command,
            task_id=f"TASK_MOCK_{scenario.id}",
            status=status,
            subgoals=subgoals,
            selected_capability=scenario.expected.capability or "desktop_app",
            router_decision=routing_decision.route.value,
            llm_used=llm_used,
            llm_usage_mode=llm_mode,
            error=error,
            output_text="Mock execution succeeded" if status == "COMPLETED" else error,
            verification_data={"verified": (status == "COMPLETED")},
            latencies={
                "total_ms": round(total_elapsed_ms, 2),
                "routing_ms": round(elapsed_routing_ms, 3),
            },
            spawned_pids=[],
            created_paths=[],
            observed_external_state={},
            recovery_action=recovery_action,
        )

    async def teardown_cleanup(self, scenario: Scenario, record: ExecutionRecord) -> None:
        pass

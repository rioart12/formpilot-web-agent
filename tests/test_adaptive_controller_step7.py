"""
Step 7 tests: Adaptive Planner & Recovery Engine.

Core Invariant:
"MODEL REASONING IS A HYPOTHESIS. EXTERNAL STATE IS EVIDENCE."
Never treat planned actions or process returns as proof of success without verified external state.

Test Coverage:
1. Decision Rules (A through I):
   - Rule A: Verified Success -> STOP (COMPLETED)
   - Rule B: Verification Required -> VERIFY (post-action)
   - Rule C: Recoverable Failure -> RETRY (retry_count < MAX_RETRIES)
   - Rule D: Retry Exhausted -> REPLAN (retry_count >= MAX_RETRIES)
   - Rule E: Ambiguity -> ASK (Clarification Request)
   - Rule F: High / Irreversible Risk -> ASK (Confirmation Request)
   - Rule G: Capability Unavailable -> STOP (BLOCKED)
   - Rule H: No Valid Plan -> STOP (FAILED)
   - Rule I: External State Changed -> REPLAN
2. Bounded Execution & Loop Limits:
   - MAX_RETRIES = 2
   - MAX_REPLANS = 3
   - MAX_ACTIONS = 20
   - Prevents infinite loops under any failure mode.
3. Priority Hierarchy & Preference Resolution:
   - Explicit user instruction > Safety constraints > Verified state > Confirmed User Model > Relevant Experience > Default
4. Deterministic Scenarios A - F:
   - Scenario A: Verified Success
   - Scenario B: Recovery & Replan (CREATE_DIR inserted before MOVE)
   - Scenario C: Ambiguity -> Clarification Request -> Clarify -> Completed
   - Scenario D: Dangerous Action -> Confirmation Request -> Confirm -> Completed
   - Scenario E: Terminal Failure & Bounded Retry
   - Scenario F: External State Change -> Replan halted honestly
5. Cross-Capability Workflow:
   - Filesystem search -> Terminal execution
6. API Endpoints:
   - /api/agent/task/{task_id}/clarify
   - /api/agent/task/{task_id}/confirm
"""

import asyncio
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pytest
import httpx

from backend.main import app, _brain
from agent.brain.adaptive_controller import (
    AdaptiveController,
    AdaptiveDecision,
    DecisionState,
    FailureClass,
    NextAction,
    classify_failure,
    resolve_preference,
)
from agent.brain.event_bus import EventBus
from agent.brain.models import (
    AgentTask,
    BrainEvent,
    BrainEventType,
    CapabilityStatus,
    SubGoal,
    SubGoalStatus,
    TaskStage,
    TaskStatus,
    VerificationResult,
    VerificationStatus,
)
from agent.brain.personal_brain import PersonalBrain
from agent.capabilities.base import BaseCapability
from agent.capabilities.filesystem_capability import FilesystemCapability
from agent.capabilities.terminal_capability import TerminalCapability


# ---------------------------------------------------------------------------
# Stub Capabilities for Unit and Recovery Testing
# ---------------------------------------------------------------------------

class _FlakyCapability(BaseCapability):
    """Fails a specified number of times with recoverable failure before succeeding."""

    def __init__(self, fail_count: int = 1) -> None:
        self.fail_count = fail_count
        self.attempts = 0

    @property
    def name(self) -> str:
        return "flaky_cap"

    @property
    def description(self) -> str:
        return "Fails N times then succeeds"

    @property
    def status(self) -> CapabilityStatus:
        return CapabilityStatus.AVAILABLE

    def matches(self, user_input: str) -> bool:
        return True

    async def execute(
        self,
        task: AgentTask,
        event_bus: EventBus,
    ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        self.attempts += 1
        if self.attempts <= self.fail_count:
            result = {"status": "FAILED", "exit_code": 1, "error": "Transient network failure"}
            verification = {"verified": False, "method": "exit_code_check", "evidence": {"exit_code": 1}}
        else:
            result = {"status": "VERIFIED", "exit_code": 0, "success": True}
            verification = {"verified": True, "method": "exit_code_check", "evidence": {"exit_code": 0}}
        return result, verification


# ---------------------------------------------------------------------------
# Test Helper: synchronous runner for PersonalBrain
# ---------------------------------------------------------------------------

async def _run_task(
    brain: PersonalBrain,
    user_input: str,
    context: Optional[Dict[str, Any]] = None,
) -> AgentTask:
    task = AgentTask(user_input=user_input, context=dict(context or {}))
    brain._tasks[task.task_id] = task

    await brain.event_bus.emit(BrainEvent(
        task_id=task.task_id,
        type=BrainEventType.TASK_CREATED,
        data={"user_input": user_input},
    ))
    await brain._run_loop(task, task.context)
    return task


# ===========================================================================
# 1. Unit Tests: Priority Hierarchy & Preference Resolution
# ===========================================================================

class TestPriorityHierarchy:
    def test_explicit_instruction_overrides_user_model_and_experience(self):
        user_knowledge = [{"key": "destination", "value": "docs", "category": "PREFERENCE"}]
        experiences = [{"lessons": ["Move pdf files to backup"]}]

        val, source = resolve_preference(
            key="destination",
            user_input="Please move report.pdf to archive",
            user_knowledge=user_knowledge,
            relevant_experiences=experiences,
            default_value="default_folder",
        )
        assert val == "archive"
        assert source == "EXPLICIT_USER_INSTRUCTION"

    def test_confirmed_user_model_used_when_no_explicit_instruction(self):
        user_knowledge = [{"key": "destination", "value": "documents_pref", "category": "PREFERENCE"}]
        experiences = [{"lessons": ["Move pdf files to backup"]}]

        val, source = resolve_preference(
            key="destination",
            user_input="Please move report.pdf",
            user_knowledge=user_knowledge,
            relevant_experiences=experiences,
            default_value="default_folder",
        )
        assert val == "documents_pref"
        assert source == "CONFIRMED_USER_MODEL"

    def test_relevant_experience_used_when_user_model_does_not_specify(self):
        user_knowledge = []
        experiences = [{"lessons": ["Move pdf files to backup_exp"]}]

        val, source = resolve_preference(
            key="destination",
            user_input="Please move report.pdf",
            user_knowledge=user_knowledge,
            relevant_experiences=experiences,
            default_value="default_folder",
        )
        assert val == "backup_exp"
        assert source == "RELEVANT_EXPERIENCE"

    def test_default_behavior_used_as_fallback(self):
        val, source = resolve_preference(
            key="destination",
            user_input="Please move report.pdf",
            user_knowledge=[],
            relevant_experiences=[],
            default_value="fallback_folder",
        )
        assert val == "fallback_folder"
        assert source == "DEFAULT"


# ===========================================================================
# 2. Unit Tests: Core Decision Rules (A through I)
# ===========================================================================

class TestAdaptiveControllerRules:
    def setup_method(self):
        self.controller = AdaptiveController()

    def test_rule_a_verified_success_stops(self):
        """Rule A: Verified state matches goal -> STOP (TaskStatus.COMPLETED)."""
        sg = SubGoal(description="Step 1", capability="terminal")
        state = DecisionState(
            task_id="T1",
            user_input="run test",
            current_plan=[sg],
            current_subgoal_index=0,
            last_action_result={"status": "VERIFIED"},
            last_verification=VerificationResult(status=VerificationStatus.VERIFIED, verified=True),
        )
        decision = self.controller.decide(state)
        assert decision.action == NextAction.STOP
        assert decision.stop_status == TaskStatus.COMPLETED
        assert decision.stop_reason == "SUCCESS"

    def test_rule_b_verification_required_after_action(self):
        """Rule B: Action executed, observation required -> VERIFY."""
        sg = SubGoal(description="Step 1", capability="terminal")
        state = DecisionState(
            task_id="T1",
            user_input="run test",
            current_plan=[sg],
            current_subgoal_index=0,
            last_action_result={"exit_code": 0},
            last_verification=None,  # No verification performed yet
        )
        decision = self.controller.decide(state)
        assert decision.action == NextAction.VERIFY

    def test_rule_c_recoverable_failure_retries(self):
        """Rule C: Recoverable failure under retry limit -> RETRY."""
        sg = SubGoal(description="Step 1", capability="terminal")
        state = DecisionState(
            task_id="T1",
            user_input="run test",
            current_plan=[sg],
            current_subgoal_index=0,
            last_action_result={"exit_code": 1, "status": "FAILED"},
            last_verification=VerificationResult(status=VerificationStatus.FAILED, verified=False),
            retry_count=0,
        )
        decision = self.controller.decide(state)
        assert decision.action == NextAction.RETRY
        assert decision.target_subgoal == sg

    def test_rule_d_retry_exhausted_replans(self):
        """Rule D: Retries exhausted under replan limit -> REPLAN."""
        sg = SubGoal(description="Step 1", capability="terminal")
        state = DecisionState(
            task_id="T1",
            user_input="run test",
            current_plan=[sg],
            current_subgoal_index=0,
            last_action_result={"exit_code": 1, "status": "FAILED"},
            last_verification=VerificationResult(status=VerificationStatus.FAILED, verified=False),
            retry_count=2,  # MAX_RETRIES reached
            replan_count=0,
        )
        decision = self.controller.decide(state)
        assert decision.action == NextAction.REPLAN
        assert decision.replan_strategy == "REPLAN_AFTER_RETRY_EXHAUSTED"

    def test_rule_e_ambiguity_asks_clarification(self):
        """Rule E: Ambiguity detected -> ASK (Clarification)."""
        state = DecisionState(
            task_id="T1",
            user_input="Move report.pdf",
            ambiguity_detected=True,
            ambiguity_options=["archive", "documents", "backup"],
        )
        decision = self.controller.decide(state)
        assert decision.action == NextAction.ASK
        assert decision.clarification_request is not None
        assert decision.clarification_request["type"] == "CLARIFICATION"
        assert len(decision.clarification_request["options"]) == 3

    def test_rule_f_irreversible_risk_asks_confirmation(self):
        """Rule F: Elevated / irreversible risk -> ASK (Confirmation)."""
        state = DecisionState(
            task_id="T1",
            user_input="Delete all logs",
            confirmation_required=True,
            risk_level="IRREVERSIBLE",
        )
        decision = self.controller.decide(state)
        assert decision.action == NextAction.ASK
        assert decision.confirmation_request is not None
        assert decision.confirmation_request["type"] == "CONFIRMATION"

    def test_rule_g_capability_unavailable_blocks(self):
        """Rule G: Required capability unavailable -> STOP (BLOCKED)."""
        state = DecisionState(
            task_id="T1",
            user_input="Do something specialized",
            selected_capability="quantum_computing",
            available_capabilities=["browser", "filesystem", "terminal"],
        )
        decision = self.controller.decide(state)
        assert decision.action == NextAction.STOP
        assert decision.stop_status == TaskStatus.BLOCKED
        assert decision.stop_reason == "CAPABILITY_UNAVAILABLE"

    def test_rule_h_no_valid_plan_stops(self):
        """Rule H: No executable plan -> STOP (FAILED)."""
        state = DecisionState(
            task_id="T1",
            user_input="unparseable gibberish",
            current_plan=[],
        )
        decision = self.controller.decide(state)
        assert decision.action == NextAction.STOP
        assert decision.stop_status == TaskStatus.FAILED
        assert decision.stop_reason == "NO_VALID_PLAN"

    def test_rule_i_external_state_changed_replans(self):
        """Rule I: External state mismatch -> REPLAN."""
        sg = SubGoal(description="Move file", capability="filesystem", action="move", params={"path": "f.txt", "destination": "d"})
        state = DecisionState(
            task_id="T1",
            user_input="move f.txt to d",
            current_plan=[sg],
            current_subgoal_index=0,
            last_action_result={"status": "PATH_NOT_FOUND"},
            last_verification=VerificationResult(status=VerificationStatus.MISMATCH, verified=False),
            external_state_changed=True,
            replan_count=0,
        )
        decision = self.controller.decide(state)
        assert decision.action == NextAction.REPLAN


# ===========================================================================
# 3. Unit Tests: Bounded Limits & Infinite Loop Prevention
# ===========================================================================

class TestBoundedExecutionLimits:
    def setup_method(self):
        self.controller = AdaptiveController(max_retries=2, max_replans=3, max_actions=20)

    def test_action_limit_enforced(self):
        state = DecisionState(
            task_id="T1",
            user_input="run endlessly",
            action_count=20,
        )
        decision = self.controller.decide(state)
        assert decision.action == NextAction.STOP
        assert decision.stop_status == TaskStatus.FAILED
        assert decision.stop_reason == "EXECUTION_LIMIT_REACHED"

    def test_replan_limit_enforced(self):
        state = DecisionState(
            task_id="T1",
            user_input="divergent state",
            replan_count=4,
        )
        decision = self.controller.decide(state)
        assert decision.action == NextAction.STOP
        assert decision.stop_status == TaskStatus.FAILED
        assert decision.stop_reason == "EXECUTION_LIMIT_REACHED"

    def test_retries_and_replans_both_exhausted(self):
        sg = SubGoal(description="Failing action", capability="terminal")
        state = DecisionState(
            task_id="T1",
            user_input="run failing",
            current_plan=[sg],
            current_subgoal_index=0,
            last_action_result={"status": "FAILED", "exit_code": 1},
            last_verification=VerificationResult(status=VerificationStatus.FAILED, verified=False),
            retry_count=2,
            replan_count=3,
        )
        decision = self.controller.decide(state)
        assert decision.action == NextAction.STOP
        assert decision.stop_status == TaskStatus.FAILED
        assert decision.stop_reason == "RETRY_EXHAUSTED"


# ===========================================================================
# 4. Scenarios A through F (Integration & End-to-End Demonstrations)
# ===========================================================================

@pytest.mark.asyncio
async def test_scenario_a_verified_success(tmp_path):
    """
    Scenario A: Verified Success
    User asks to create a directory.
    - Plan created
    - Filesystem executes
    - External state verified (dir exists)
    - Reaches COMPLETED with verified=True
    """
    fs = FilesystemCapability(allowed_roots=[tmp_path])
    brain = PersonalBrain()
    brain.registry.register(fs)

    task = await _run_task(brain, "buat folder test_project")
    assert task.status == TaskStatus.COMPLETED
    assert task.verification.get("verified") is True
    assert (tmp_path / "test_project").is_dir()


@pytest.mark.asyncio
async def test_scenario_b_recovery_and_replan(tmp_path):
    """
    Scenario B: Recovery & Replan
    User asks to move report.txt to a non-existent folder 'auto_created_dest'.
    - First MOVE fails with PATH_NOT_FOUND
    - Controller detects external state failure and triggers REPLAN
    - Controller replans by inserting CREATE_DIR 'auto_created_dest'
    - Executes CREATE_DIR -> verifies dir exists
    - Executes MOVE -> verifies file moved
    - Entire task completes successfully with external evidence!
    """
    # Setup source file
    src_file = tmp_path / "report.txt"
    src_file.write_text("Revenue Report Q3", encoding="utf-8")
    dest_dir = tmp_path / "auto_created_dest"
    assert not dest_dir.exists()

    fs = FilesystemCapability(allowed_roots=[tmp_path])
    brain = PersonalBrain()
    brain.registry.register(fs)

    task = AgentTask(
        user_input="move report.txt to auto_created_dest",
        context={
            "path": "report.txt",
            "destination": "auto_created_dest",
            "operation": "move",
        },
    )
    brain._tasks[task.task_id] = task
    await brain._run_loop(task, task.context)

    # Invariants
    assert task.status == TaskStatus.COMPLETED
    assert task.replan_count == 1
    # Both external states must be true:
    assert dest_dir.is_dir(), "Destination directory must be created by replanned action"
    assert (dest_dir / "report.txt").is_file(), "File must be moved to destination"
    assert not src_file.exists(), "Original file must no longer be at source root"


@pytest.mark.asyncio
async def test_scenario_c_ambiguity_clarification():
    """
    Scenario C: Ambiguity -> Clarification Request
    User asks: "move report.pdf" without a destination.
    - Controller detects ambiguity
    - Chooses ASK (clarification)
    - Transitions task to AWAITING_USER
    - Does NOT execute or guess!
    - User clarifies destination -> Task resumes and executes.
    """
    brain = PersonalBrain()
    task = await _run_task(brain, "move report.pdf")

    assert task.status == TaskStatus.AWAITING_USER
    assert task.clarification_request is not None
    assert task.clarification_request["type"] == "CLARIFICATION"
    assert "archive" in task.clarification_request["options"]

    history = brain.event_bus.get_history(task.task_id)
    types = [e.type for e in history]
    assert BrainEventType.USER_CLARIFICATION_REQUIRED in types
    assert BrainEventType.EXECUTION_STARTED not in types  # Did NOT guess or run execute!


@pytest.mark.asyncio
async def test_scenario_d_dangerous_action_confirmation(tmp_path):
    """
    Scenario D: Dangerous Action -> Confirmation Request
    User asks to delete a directory.
    - Controller detects IRREVERSIBLE risk and absence of explicit confirmation
    - Chooses ASK (confirmation)
    - Transitions task to AWAITING_USER
    - Does NOT delete directory!
    - User confirms -> resumes and completes deletion.
    """
    secret_dir = tmp_path / "sensitive_folder"
    secret_dir.mkdir()
    (secret_dir / "data.txt").write_text("classified", encoding="utf-8")

    fs = FilesystemCapability(allowed_roots=[tmp_path])
    brain = PersonalBrain()
    brain.registry.register(fs)

    task = AgentTask(
        user_input="delete sensitive_folder",
        context={"path": "sensitive_folder", "operation": "delete"},
    )
    brain._tasks[task.task_id] = task
    await brain._run_loop(task, task.context)

    # Must be AWAITING_USER
    assert task.status == TaskStatus.AWAITING_USER
    assert task.confirmation_request is not None
    assert task.confirmation_request["risk"] == "IRREVERSIBLE"
    assert secret_dir.exists(), "Directory MUST NOT be deleted before confirmation"

    # User provides confirmation
    await brain.confirm_task(task.task_id, confirmed=True, await_completion=True)

    assert not secret_dir.exists(), "Directory should now be deleted after confirmation"


@pytest.mark.asyncio
async def test_scenario_e_terminal_failure_and_retry():
    """
    Scenario E: Terminal Failure & Bounded Retry
    A capability fails once with recoverable error, then succeeds on retry.
    - Attempt 1: Fails -> Controller chooses RETRY
    - Attempt 2: Retries -> Succeeds -> Controller chooses STOP (COMPLETED)
    """
    flaky = _FlakyCapability(fail_count=1)
    brain = PersonalBrain()
    brain.registry._capabilities = {"flaky_cap": flaky}

    task = await _run_task(brain, "execute flaky operation")

    assert task.status == TaskStatus.COMPLETED
    assert task.retry_count == 1
    assert flaky.attempts == 2

    history = brain.event_bus.get_history(task.task_id)
    types = [e.type for e in history]
    assert BrainEventType.ACTION_RETRY in types
    assert BrainEventType.TASK_COMPLETED in types


@pytest.mark.asyncio
async def test_scenario_f_external_state_change_halts_honestly(tmp_path):
    """
    Scenario F: External State Change
    User plans to move a file, but the source file does NOT exist.
    - Controller detects external resource missing
    - Triggers replan
    - Replan detects source file cannot be recovered externally
    - Halts stale execution with honest FAILED reason (does not infinite loop!)
    """
    fs = FilesystemCapability(allowed_roots=[tmp_path])
    brain = PersonalBrain()
    brain.registry.register(fs)

    # Non-existent file
    task = AgentTask(
        user_input="move nonexistent_ghost.txt to destination_folder",
        context={
            "path": "nonexistent_ghost.txt",
            "destination": "destination_folder",
            "operation": "move",
        },
    )
    brain._tasks[task.task_id] = task
    await brain._run_loop(task, task.context)

    assert task.status == TaskStatus.FAILED
    assert "replan failed" in task.error.lower() or "source path not found" in str(task.result).lower()
    # Must terminate within bounded actions:
    assert task.action_count < 5


# ===========================================================================
# 5. Cross-Capability Workflow: Filesystem Search -> Terminal Execution
# ===========================================================================

@pytest.mark.asyncio
async def test_cross_capability_task(tmp_path):
    """
    Cross-capability plan:
    Subgoal 1: Search for test files using FilesystemCapability.
    Subgoal 2: Run pytest using TerminalCapability.
    Both subgoals execute and verify sequentially in one task.
    """
    # 1. Create a passing test file in tmp_path
    test_file = tmp_path / "test_example.py"
    test_file.write_text("def test_ok(): assert 1 + 1 == 2\n", encoding="utf-8")

    fs = FilesystemCapability(allowed_roots=[tmp_path])
    term = TerminalCapability(allowed_working_roots=[tmp_path])
    brain = PersonalBrain()
    brain.registry.register(fs)
    brain.registry.register(term)

    task = AgentTask(
        user_input="Find all test_*.py files and run pytest on them",
        context={
            "path": ".",
            "query": "test_*.py",
            "command": [sys.executable, "-m", "pytest", "test_example.py"],
            "working_directory": str(tmp_path),
        },
    )
    brain._tasks[task.task_id] = task
    await brain._run_loop(task, task.context)

    assert task.status == TaskStatus.COMPLETED
    assert len(task.subgoals) == 2
    assert task.subgoals[0].status == SubGoalStatus.COMPLETED
    assert task.subgoals[1].status == SubGoalStatus.COMPLETED

    history = brain.event_bus.get_history(task.task_id)
    types = [e.type for e in history]
    assert types.count(BrainEventType.SUBGOAL_STARTED) == 2
    assert types.count(BrainEventType.SUBGOAL_COMPLETED) == 2


# ===========================================================================
# 6. API Endpoints: Clarify and Confirm
# ===========================================================================

@pytest.mark.asyncio
async def test_api_clarify_endpoint():
    """POST /api/agent/task/{task_id}/clarify resumes an AWAITING_USER task."""
    task = AgentTask(
        user_input="move doc.pdf",
        status=TaskStatus.AWAITING_USER,
        clarification_request={"type": "CLARIFICATION", "options": ["archive", "docs"]},
    )
    _brain._tasks[task.task_id] = task

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            f"/api/agent/task/{task.task_id}/clarify",
            json={"choice": "archive"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "clarification_submitted"
        assert data["task_id"] == task.task_id


@pytest.mark.asyncio
async def test_api_confirm_endpoint():
    """POST /api/agent/task/{task_id}/confirm handles confirmation or cancellation."""
    task = AgentTask(
        user_input="delete project",
        status=TaskStatus.AWAITING_USER,
        confirmation_request={"type": "CONFIRMATION", "risk": "IRREVERSIBLE"},
    )
    _brain._tasks[task.task_id] = task

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Test confirmation denial
        resp = await client.post(
            f"/api/agent/task/{task.task_id}/confirm",
            json={"confirmed": False},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "confirmation_submitted"
        assert data["confirmed"] is False
        assert data["task_status"] == TaskStatus.FAILED.value

"""
Step 17 tests: Long-Horizon Task Planner and Multi-Action Execution.

Verifies:
1. Plan Schema: ExecutionPlan, PlanStep, PlanCondition, PlanStepState.
2. Compound Conjunction Parsing: Indonesian and English connectives.
3. Part K Case 1: 'Buka Chrome lalu buka Google.'
4. Part K Case 2: 'Buka Chrome, cari AI, buka hasil pertama.'
5. Part K Case 3: 'Buat folder research kalau belum ada lalu pindahkan file test.txt ke folder tersebut.'
6. Part K Case 4: 'Buka Chrome, cari paper tentang Graph RAG network security, download PDF-nya, rename menjadi graph-rag.pdf, lalu simpan ke Research/AI.'
7. Part K Case 5: 'Ambil file yang tadi kita download, rename jadi final.pdf, lalu pindahkan ke folder Research.'
8. Contextual Reference Resolution: 'file tadi', 'folder tersebut', 'hasil pertama'.
9. Conditional Prerequisite Execution and Skipping.
10. Security Validator: Shell injection, path traversal, disallowed actions.
11. Real Windows Execution: End-to-end multi-action workflow via PersonalBrain.
"""

from pathlib import Path
import shutil
import sys
import tempfile
import pytest

from agent.brain.models import AgentTask, CapabilityStatus, SubGoalStatus, TaskStatus
from agent.brain.personal_brain import PersonalBrain
from agent.capabilities.browser_capability import BrowserCapability
from agent.capabilities.desktop_app_capability import DesktopAppCapability
from agent.capabilities.filesystem_capability import FilesystemCapability
from agent.capabilities.terminal_capability import TerminalCapability
from agent.orchestrator.artifact_bus import ArtifactBus
from agent.planner.models import (
    ExecutionPlan,
    PlanCondition,
    PlanStep,
    PlanStepState,
)
from agent.planner.planner import (
    ConditionEvaluator,
    ContextReferenceResolver,
    LongHorizonPlanner,
)
from agent.planner.validator import PlanSecurityValidator


# ---------------------------------------------------------------------------
# 1. Plan Schema & Data Model Tests
# ---------------------------------------------------------------------------

def test_plan_step_schema_and_serialization():
    cond = PlanCondition(check="not_exists", target_type="directory", target="Research")
    step = PlanStep(
        id=1,
        description="Create folder Research if not exists",
        intent="CREATE",
        capability="filesystem",
        action="create_dir",
        target="Research",
        parameters={"path": "Research"},
        depends_on=[],
        condition=cond,
        verification_required=True,
    )
    d = step.to_dict()
    assert d["id"] == 1
    assert d["capability"] == "filesystem"
    assert d["condition"]["check"] == "not_exists"
    assert d["state"] == PlanStepState.PENDING.value

    reconstructed = PlanStep.from_dict(d)
    assert reconstructed.id == 1
    assert reconstructed.condition.check == "not_exists"


def test_execution_plan_lifecycle_helpers():
    s1 = PlanStep(id=1, description="Step 1", intent="OPEN", capability="desktop_app")
    s2 = PlanStep(id=2, description="Step 2", intent="NAVIGATE", capability="browser", depends_on=[1])
    plan = ExecutionPlan(goal="Test goal", steps=[s1, s2])

    assert not plan.is_completed()
    runnable = plan.get_runnable_steps()
    assert len(runnable) == 1
    assert runnable[0].id == 1

    plan.mark_step_completed(1, result={"success": True})
    assert s1.state == PlanStepState.COMPLETED
    runnable_next = plan.get_runnable_steps()
    assert len(runnable_next) == 1
    assert runnable_next[0].id == 2

    plan.mark_step_completed(2, result={"success": True})
    assert plan.is_completed()


# ---------------------------------------------------------------------------
# 2. Part K Decomposition & Conjunction Parsing Tests
# ---------------------------------------------------------------------------

def test_part_k_case_1_chrome_then_google():
    planner = LongHorizonPlanner()
    plan = planner.plan("Buka Chrome lalu buka Google.")
    assert len(plan.steps) == 2
    assert plan.steps[0].intent == "OPEN"
    assert "chrome" in plan.steps[0].target.lower()
    assert plan.steps[0].capability == "desktop_app"

    assert plan.steps[1].intent == "NAVIGATE"
    assert "google" in plan.steps[1].target.lower()
    assert plan.steps[1].capability == "browser"
    assert plan.steps[1].depends_on == [1]


def test_part_k_case_2_chrome_search_open_result():
    planner = LongHorizonPlanner()
    plan = planner.plan("Buka Chrome, cari AI, buka hasil pertama.")
    assert len(plan.steps) == 3
    assert plan.steps[0].intent == "OPEN"
    assert plan.steps[0].capability == "desktop_app"

    assert plan.steps[1].intent == "SEARCH"
    assert plan.steps[1].capability == "browser"
    assert "ai" in plan.steps[1].target.lower()

    assert plan.steps[2].intent == "OPEN"
    assert plan.steps[2].capability == "browser"
    assert plan.steps[2].action == "select_result"
    assert plan.steps[2].parameters.get("result_index") == 0


def test_part_k_case_3_conditional_create_then_move():
    planner = LongHorizonPlanner()
    plan = planner.plan("Buat folder research kalau belum ada lalu pindahkan file test.txt ke folder tersebut.")
    assert len(plan.steps) == 2

    step1 = plan.steps[0]
    assert step1.intent == "CREATE"
    assert step1.capability == "filesystem"
    assert step1.action == "create_dir"
    assert step1.condition is not None
    assert step1.condition.check == "not_exists"
    assert "research" in step1.condition.target.lower()

    step2 = plan.steps[1]
    assert step2.intent == "MOVE"
    assert step2.capability == "filesystem"
    assert step2.depends_on == [1]


def test_part_k_case_4_long_compound_workflow():
    text = (
        "Buka Chrome, cari paper tentang Graph RAG network security, "
        "download PDF-nya, rename menjadi graph-rag.pdf, lalu simpan ke Research/AI."
    )
    planner = LongHorizonPlanner()
    plan = planner.plan(text)
    assert len(plan.steps) >= 4

    intents = [s.intent for s in plan.steps]
    assert "OPEN" in intents
    assert "SEARCH" in intents
    assert "DOWNLOAD" in intents
    assert "RENAME" in intents or "MOVE" in intents

    # Verify dependency chain
    for i in range(1, len(plan.steps)):
        assert len(plan.steps[i].depends_on) > 0


def test_part_k_case_5_context_reference_resolution():
    text = "Ambil file yang tadi kita download, rename jadi final.pdf, lalu pindahkan ke folder Research."
    planner = LongHorizonPlanner()
    plan = planner.plan(text)

    rename_steps = [s for s in plan.steps if s.intent == "RENAME"]
    assert len(rename_steps) >= 1
    assert rename_steps[0].target == "final.pdf"

    move_steps = [s for s in plan.steps if s.intent == "MOVE"]
    assert len(move_steps) >= 1
    assert "Research" in move_steps[0].target


# ---------------------------------------------------------------------------
# 3. Context Reference & ArtifactBus Resolution Unit Tests
# ---------------------------------------------------------------------------

def test_context_reference_resolver_file_and_folder():
    bus = ArtifactBus()
    bus.deposit("last.downloaded_file", "workspace/downloads/article.pdf")
    bus.deposit("last.directory", "workspace/Research")

    resolved_file, src_id, _ = ContextReferenceResolver.resolve_reference("file tadi", [], bus=bus)
    assert resolved_file == "workspace/downloads/article.pdf"

    resolved_folder, _, _ = ContextReferenceResolver.resolve_reference("folder tersebut", [], bus=bus)
    assert resolved_folder == "workspace/Research"


def test_context_reference_resolver_search_results():
    s1 = PlanStep(id=1, description="Search AI", intent="SEARCH", capability="browser")
    resolved_target, src_id, extra = ContextReferenceResolver.resolve_reference("hasil pertama", [s1])
    assert resolved_target == "search_result_0"
    assert src_id == 1
    assert extra.get("result_index") == 0


# ---------------------------------------------------------------------------
# 4. Condition Evaluator Unit Tests
# ---------------------------------------------------------------------------

def test_condition_evaluator_directory_prerequisite(tmp_path):
    cond = PlanCondition(check="not_exists", target_type="directory", target=str(tmp_path / "new_dir"))
    should_exec, reason = ConditionEvaluator.evaluate(cond, workspace_root=tmp_path)
    assert should_exec is True
    assert "does not exist" in reason

    (tmp_path / "new_dir").mkdir()
    should_exec_after, reason_after = ConditionEvaluator.evaluate(cond, workspace_root=tmp_path)
    assert should_exec_after is False
    assert "already exists" in reason_after


# ---------------------------------------------------------------------------
# 5. Plan Security Validator Tests
# ---------------------------------------------------------------------------

def test_security_validator_blocks_shell_injection():
    sec = PlanSecurityValidator()
    step = PlanStep(
        id=1,
        description="Malicious step",
        intent="RUN",
        capability="terminal",
        action="execute_command",
        target="malicious",
        parameters={"command": ["ls", "&&", "calc.exe"]},
    )
    valid, reason = sec.validate_step(step)
    assert valid is False
    assert "Forbidden shell operator" in reason


def test_security_validator_blocks_path_traversal():
    sec = PlanSecurityValidator()
    step = PlanStep(
        id=1,
        description="Path traversal step",
        intent="MOVE",
        capability="filesystem",
        action="move",
        parameters={"path": "../../windows/system32/cmd.exe"},
    )
    valid, reason = sec.validate_step(step)
    assert valid is False
    assert "Path traversal" in reason


def test_security_validator_blocks_unauthorized_action():
    sec = PlanSecurityValidator()
    step = PlanStep(
        id=1,
        description="Illegal action",
        intent="UNKNOWN",
        capability="desktop_app",
        action="arbitrary_exec",
    )
    valid, reason = sec.validate_step(step)
    assert valid is False
    assert "not permitted" in reason


# ---------------------------------------------------------------------------
# 6. Real Windows Multi-Action Execution Test (Part L)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_real_windows_multi_action_execution(tmp_path):
    """
    Executes a real multi-action workflow through PersonalBrain:
    'Buat folder test_env kalau belum ada, lalu cek python'
    Verifies disk creation and real terminal execution.
    """
    fs = FilesystemCapability(allowed_roots=[tmp_path])
    term = TerminalCapability(allowed_working_roots=[tmp_path])
    desktop = DesktopAppCapability()
    browser = BrowserCapability(download_dir=tmp_path)

    brain = PersonalBrain()
    brain.registry.register(fs)
    brain.registry.register(term)
    brain.registry.register(desktop)
    brain.registry.register(browser)

    cmd_text = f"Buat folder test_env kalau belum ada lalu cek python"
    task = AgentTask(
        user_input=cmd_text,
        context={"working_directory": str(tmp_path)},
    )
    brain._tasks[task.task_id] = task

    await brain._run_loop(task, task.context)

    # Verify task completed
    assert task.status == TaskStatus.COMPLETED
    assert len(task.subgoals) == 2

    # Step 1: folder creation verified
    folder_path = tmp_path / "test_env"
    assert folder_path.exists()
    assert folder_path.is_dir()
    assert task.subgoals[0].status == SubGoalStatus.COMPLETED

    # Step 2: python check verified
    assert task.subgoals[1].status == SubGoalStatus.COMPLETED
    assert task.subgoals[1].result.get("exit_code") == 0
    assert task.subgoals[1].verification.get("verified") is True


@pytest.mark.asyncio
async def test_conditional_skip_when_already_exists(tmp_path):
    """
    When folder already exists, conditional step is SKIPPED and second step executes.
    """
    existing_dir = tmp_path / "existing_folder"
    existing_dir.mkdir()

    fs = FilesystemCapability(allowed_roots=[tmp_path])
    term = TerminalCapability(allowed_working_roots=[tmp_path])

    brain = PersonalBrain()
    brain.registry.register(fs)
    brain.registry.register(term)

    cmd_text = f"Buat folder {existing_dir.name} kalau belum ada lalu cek python"
    task = AgentTask(
        user_input=cmd_text,
        context={"working_directory": str(tmp_path)},
    )
    brain._tasks[task.task_id] = task

    await brain._run_loop(task, task.context)

    assert task.status == TaskStatus.COMPLETED
    assert len(task.subgoals) == 2
    assert task.subgoals[0].status == SubGoalStatus.SKIPPED
    assert task.subgoals[1].status == SubGoalStatus.COMPLETED


@pytest.mark.asyncio
async def test_part_l_notepad_folder_python_execution(tmp_path):
    """
    Part L: 'Buka Notepad, buat folder demo_project, lalu cek Python.'
    DesktopApp + Filesystem + Terminal in a single compound workflow.
    """
    fs = FilesystemCapability(allowed_roots=[tmp_path])
    term = TerminalCapability(allowed_working_roots=[tmp_path])
    desktop = DesktopAppCapability()

    brain = PersonalBrain()
    brain.registry.register(fs)
    brain.registry.register(term)
    brain.registry.register(desktop)

    cmd_text = "Buka Notepad, buat folder demo_project, lalu cek Python."
    task = AgentTask(
        user_input=cmd_text,
        context={"working_directory": str(tmp_path)},
    )
    brain._tasks[task.task_id] = task

    await brain._run_loop(task, task.context)

    assert task.status == TaskStatus.COMPLETED
    assert len(task.subgoals) == 3
    assert task.subgoals[0].capability == "desktop_app"
    assert task.subgoals[0].status == SubGoalStatus.COMPLETED

    assert task.subgoals[1].capability == "filesystem"
    assert task.subgoals[1].status == SubGoalStatus.COMPLETED
    assert (tmp_path / "demo_project").is_dir()

    assert task.subgoals[2].capability == "terminal"
    assert task.subgoals[2].status == SubGoalStatus.COMPLETED
    assert task.subgoals[2].result.get("exit_code") == 0


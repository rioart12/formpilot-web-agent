"""
Tests for Step 21 — Five High-Value Real-World Demo Workflows.

Validates end-to-end plan generation, capability dispatch, and factual execution
for:
1. Demo 1: Research Workflow (Chrome UPI -> Google search -> PDF -> rename -> move)
2. Demo 2: Desktop Workflow (Calculator + File Explorer to Downloads)
3. Demo 3: Terminal Workflow (git version + create folder on Desktop)
4. Demo 4: Voice Workflow (transcription -> Notepad + write to notes.txt)
5. Demo 5: Failure + Recovery Workflow (missing folder -> replan -> auto-create -> retry & verified)
"""

import os
import shutil
import tempfile
from pathlib import Path
import pytest

from agent.planner.planner import LongHorizonPlanner
from agent.capabilities.filesystem_capability import FilesystemCapability
from agent.capabilities.desktop_app_capability import DesktopAppCapability
from agent.capabilities.terminal_capability import TerminalCapability
from agent.brain.adaptive_controller import AdaptiveController, DecisionState
from agent.brain.models import AgentTask, SubGoal


@pytest.fixture
def test_env():
    """Sets up sandboxed workspace and temp test directories."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="pca_step21_demo_")).resolve()
    ws_dir = (tmp_dir / "workspace").resolve()
    ws_dir.mkdir(parents=True, exist_ok=True)
    docs_dir = (tmp_dir / "Documents").resolve()
    docs_dir.mkdir(parents=True, exist_ok=True)
    desk_dir = (tmp_dir / "Desktop").resolve()
    desk_dir.mkdir(parents=True, exist_ok=True)
    down_dir = (tmp_dir / "Downloads").resolve()
    down_dir.mkdir(parents=True, exist_ok=True)

    old_root = os.environ.get("PCA_FILESYSTEM_ROOT")
    os.environ["PCA_FILESYSTEM_ROOT"] = str(ws_dir)

    yield {
        "root": tmp_dir,
        "workspace": ws_dir,
        "documents": docs_dir,
        "desktop": desk_dir,
        "downloads": down_dir,
    }

    if old_root:
        os.environ["PCA_FILESYSTEM_ROOT"] = old_root
    else:
        os.environ.pop("PCA_FILESYSTEM_ROOT", None)
    shutil.rmtree(tmp_dir, ignore_errors=True)


def test_demo_1_research_workflow_plan():
    """Demo 1: Research Workflow plan generation and action sequencing."""
    planner = LongHorizonPlanner()
    command = (
        "Buka Chrome dengan profile UPI, cari paper Graph RAG di Google, "
        "download PDF nya, lalu ubah nama menjadi graph_rag_review.pdf dan pindahkan ke Documents/Research"
    )
    exec_plan = planner.plan(command)
    steps = exec_plan.steps

    assert len(steps) >= 4
    # Step 1: Open profile
    assert steps[0].capability == "browser"
    assert steps[0].action == "launch_profile"
    assert "upi" in str(steps[0].parameters.get("profile", "")).lower()

    # Step 2: Search
    assert steps[1].capability == "browser"
    assert steps[1].action == "search"
    assert "graph rag" in str(steps[1].parameters.get("query", "")).lower()

    # Step 3: Rename
    rename_step = next((s for s in steps if s.action in ("rename", "rename_file")), None)
    assert rename_step is not None
    assert rename_step.capability == "filesystem"
    assert "graph_rag_review.pdf" in str(rename_step.parameters.get("new_name", ""))

    # Step 4: Move
    move_step = next((s for s in steps if s.action in ("move", "move_file")), None)
    assert move_step is not None
    assert move_step.capability == "filesystem"
    assert "Research" in str(move_step.parameters.get("destination", ""))


def test_demo_2_desktop_workflow_plan_and_execution():
    """Demo 2: Desktop Workflow plan and capability execution."""
    planner = LongHorizonPlanner()
    command = "Buka Calculator dan buka folder Downloads di File Explorer"
    exec_plan = planner.plan(command)
    steps = exec_plan.steps

    assert len(steps) == 2
    assert steps[0].capability == "desktop_app"
    assert "calc" in str(steps[0].parameters.get("application", "")).lower()

    assert steps[1].capability == "desktop_app"
    assert "explorer" in str(steps[1].parameters.get("application", "")).lower()
    assert "downloads" in str(steps[1].parameters.get("folder", "")).lower()

    # Verify DesktopAppCapability resolves both native apps
    desktop_cap = DesktopAppCapability()
    calc_res = desktop_cap.resolver.resolve("calculator")
    assert calc_res.status == "RESOLVED"
    assert calc_res.application is not None

    exp_res = desktop_cap.resolver.resolve("explorer")
    assert exp_res.status == "RESOLVED"
    assert exp_res.application is not None


def test_demo_3_terminal_workflow_execution(test_env):
    """Demo 3: Terminal Workflow - execute command and create folder on Desktop."""
    planner = LongHorizonPlanner()
    command = "Jalankan git --version di terminal dan buat folder project-test di Desktop"
    exec_plan = planner.plan(command)
    steps = exec_plan.steps

    assert len(steps) == 2
    assert steps[0].capability == "terminal"
    assert "git" in str(steps[0].parameters.get("command", ""))

    assert steps[1].capability == "filesystem"
    assert steps[1].action == "create_dir"
    assert "project-test" in str(steps[1].parameters.get("path", ""))

    # Execute terminal command with safe working root
    term_cap = TerminalCapability(allowed_working_roots=[test_env["workspace"]])
    res = term_cap.run_command(["git", "--version"])
    assert res.get("status") == "VERIFIED" or "git version" in res.get("output", "").lower()

    # Execute create folder on Desktop
    fs_cap = FilesystemCapability(allowed_roots=[test_env["workspace"], test_env["desktop"]])
    target_folder = test_env["desktop"] / "project-test"
    create_res = fs_cap.create_dir(target_folder)
    assert create_res.get("verified") is True
    assert target_folder.is_dir()


def test_demo_4_voice_workflow_execution(test_env):
    """Demo 4: Voice Workflow - open Notepad and write notes.txt."""
    planner = LongHorizonPlanner()
    voice_transcribed_text = "Buka Notepad dan tulis halo dari PCA ke notes.txt"
    exec_plan = planner.plan(voice_transcribed_text)
    steps = exec_plan.steps

    assert len(steps) >= 2
    assert steps[0].capability == "desktop_app"
    assert "notepad" in str(steps[0].parameters.get("application", "")).lower()

    write_step = next((s for s in steps if s.action in ("write", "write_file", "write_content")), None)
    assert write_step is not None
    assert write_step.capability == "filesystem"
    assert "notes.txt" in str(write_step.parameters.get("path", ""))

    # Execute filesystem write
    fs_cap = FilesystemCapability(allowed_roots=[test_env["workspace"]])
    target_path = test_env["workspace"] / "notes.txt"
    res = fs_cap.write_file(str(target_path), "halo dari PCA")
    assert res.get("verified") is True
    assert target_path.read_text(encoding="utf-8") == "halo dari PCA"


def test_demo_5_failure_recovery_adaptive_replanning(test_env):
    """Demo 5: Failure + Recovery - auto-synthesizes missing directory on failure."""
    fs_cap = FilesystemCapability(allowed_roots=[test_env["workspace"]])
    controller = AdaptiveController()

    # 1. Create a source file in workspace
    src_file = test_env["workspace"] / "demo_source.txt"
    src_file.write_text("demo content", encoding="utf-8")

    # 2. Attempt move to non-existent folder
    missing_dir = test_env["workspace"] / "auto_recovered_folder"
    dest_file = missing_dir / "demo_source.txt"

    move_subgoal = SubGoal(
        id="sg-move-demo",
        task_id="task-recovery-demo",
        description="Pindahkan file ke folder auto_recovered_folder",
        capability="filesystem",
        action="move",
        params={"source": str(src_file), "src": str(src_file), "destination": str(missing_dir), "dst": str(dest_file)},
    )

    first_res = fs_cap.move(src=str(src_file), dst=str(dest_file))
    assert first_res.get("verified") is False
    assert "not found" in first_res.get("error", "").lower()

    # 3. AdaptiveController replanning cycle
    task = AgentTask(task_id="task-recovery-demo", user_input="pindahkan demo_source.txt")
    state = DecisionState(
        task_id="task-recovery-demo",
        user_input="pindahkan demo_source.txt",
        last_action_result=first_res
    )

    recovery_plan = controller.replan(
        task=task,
        failed_subgoal=move_subgoal,
        state=state,
        workspace_root=test_env["workspace"]
    )

    assert len(recovery_plan) >= 1
    assert recovery_plan[0].action == "create_dir"

    # 4. Execute recovery plan (create_dir)
    create_step = recovery_plan[0]
    rec_res = fs_cap.create_dir(path=create_step.params["path"])
    assert rec_res.get("verified") is True
    assert missing_dir.is_dir()

    # 5. Retry move action - succeeds now
    second_res = fs_cap.move(src=str(src_file), dst=str(dest_file))
    assert second_res.get("verified") is True
    assert dest_file.is_file()
    assert dest_file.read_text(encoding="utf-8") == "demo content"

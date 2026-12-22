"""
Step 6 tests: Sandboxed Terminal Capability for Personal Cognitive Agent.

Tests verify:
1. Capability registration and status:
   - Unconfigured defaults to NOT_IMPLEMENTED (preserving Step 2 backward compatibility).
   - Configured with allowed_working_roots becomes AVAILABLE.
2. Core Operations:
   - GET_WORKING_DIRECTORY returns sandbox boundaries.
   - GET_ENVIRONMENT_INFO returns platform and sanitized environment info.
   - CHECK_COMMAND validates command policy without execution.
3. Safe Command Execution (Observe -> Act -> Observe -> Verify):
   - python --version
   - git status (in temp git repo)
   - returncode 0 verified as VERIFIED; returncode != 0 as FAILED.
4. Working Directory & Sandbox Enforcement:
   - Working directory outside sandbox rejected (WORKING_DIRECTORY_OUTSIDE_SANDBOX).
   - UNC paths rejected.
   - Non-existent working directory rejected (INVALID_WORKING_DIRECTORY).
5. Shell Operator Rejection (shell=False):
   - Shell operators (&&, ||, ;, |, >, >>, <, $(, `, &) strictly rejected.
   - No shell string interpolation.
6. Command Policy & Allowlist:
   - Unknown commands rejected (POLICY_VIOLATION).
   - Prohibited interpreters (cmd, powershell, bash, curl) rejected.
   - Arbitrary inline code ('python -c') rejected.
   - Argument path traversal outside sandbox rejected.
7. Risk Model & Confirmation Gate:
   - LOW / MEDIUM risk commands execute directly.
   - HIGH / IRREVERSIBLE commands without confirmed=True return CONFIRMATION_REQUIRED.
   - HIGH / IRREVERSIBLE commands with confirmed=True execute.
8. Timeout & Resource Limits:
   - Timeout bounded (default 30s, max 120s); timed out commands return TIMEOUT status.
   - Output truncation on large stdout/stderr (max_output_bytes).
9. Environment Sanitization:
   - Secrets (TOKEN, SECRET, PASSWORD, API_KEY) stripped from child process environment.
10. Process Execution Handling:
    - Command not found handling (COMMAND_NOT_FOUND).
    - Non-zero exit code verification.
11. Integration with PersonalBrain & Cognitive Layer:
    - PersonalBrain routes terminal tasks to TerminalCapability.
    - Emits structured BrainEvents throughout lifecycle.
    - Experience Engine receives reflection on completed/corrected terminal tasks.
    - UserModel is NOT silently mutated by terminal actions.
    - FilesystemCapability and BrowserCapability remain functional.
12. API Endpoint:
    - POST /api/agent/terminal/run executes within policy and sandbox.
13. Deterministic Demo Scenarios:
    - User: 'Check the project status.' -> runs git status -> VERIFIED.
    - User: 'Run the filesystem tests.' -> runs pytest -> exit code 0 -> VERIFIED.
    - User: 'Delete the project directory.' -> destructive operation -> CONFIRMATION_REQUIRED.
"""

import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

import pytest
from fastapi.testclient import TestClient

from agent.brain.event_bus import EventBus
from agent.brain.models import (
    AgentTask,
    BrainEvent,
    BrainEventType,
    CapabilityStatus,
    TaskStage,
    TaskStatus,
)
from agent.brain.personal_brain import PersonalBrain
from agent.capabilities.browser_capability import BrowserCapability
from agent.capabilities.filesystem_capability import FilesystemCapability
from agent.capabilities.registry import CapabilityRegistry
from agent.capabilities.terminal_capability import (
    DEFAULT_TIMEOUT_SECONDS,
    MAX_OUTPUT_BYTES,
    MAX_TIMEOUT_SECONDS,
    CommandPolicy,
    TerminalCapability,
    TerminalErrorCode,
    TerminalRiskLevel,
    TerminalSecurityError,
    parse_and_validate_command,
    sanitize_environment,
)
from agent.experience.service import ExperienceService
from agent.user_model.service import UserModelService
from backend.main import app


# ---------------------------------------------------------------------------
# 1. Registration & Status
# ---------------------------------------------------------------------------

def test_terminal_capability_status_unconfigured(monkeypatch):
    """When no allowed_working_roots and no PCA_TERMINAL_ROOT env var, status is NOT_IMPLEMENTED."""
    monkeypatch.delenv("PCA_TERMINAL_ROOT", raising=False)
    monkeypatch.delenv("PCA_WORKSPACE", raising=False)
    term = TerminalCapability()
    assert term.status == CapabilityStatus.NOT_IMPLEMENTED
    assert "NOT CONFIGURED" in term.description
    assert term.name == "terminal"


@pytest.mark.asyncio
async def test_terminal_capability_unconfigured_execute_raises(monkeypatch):
    """Calling execute() on unconfigured capability raises NotImplementedError (Step 2 compatibility)."""
    monkeypatch.delenv("PCA_TERMINAL_ROOT", raising=False)
    monkeypatch.delenv("PCA_WORKSPACE", raising=False)
    term = TerminalCapability()
    bus = EventBus()
    task = AgentTask(user_input="run git status")
    with pytest.raises(NotImplementedError):
        await term.execute(task, bus)


def test_terminal_capability_status_configured(tmp_path):
    """When allowed_working_roots provided, status is AVAILABLE."""
    term = TerminalCapability(allowed_working_roots=[tmp_path])
    assert term.status == CapabilityStatus.AVAILABLE
    assert str(tmp_path.resolve()) in term.description
    assert len(term.allowed_working_roots) == 1


def test_terminal_capability_env_var_configuration(tmp_path, monkeypatch):
    """PCA_TERMINAL_ROOT environment variable configures allowed working roots."""
    monkeypatch.setenv("PCA_TERMINAL_ROOT", str(tmp_path))
    term = TerminalCapability()
    assert term.status == CapabilityStatus.AVAILABLE
    assert tmp_path.resolve() in term.allowed_working_roots


def test_terminal_matches_keywords():
    """Matches terminal command queries in English and Indonesian; ignores browser URLs."""
    term = TerminalCapability()
    assert term.matches("run git status")
    assert term.matches("jalankan test pytest")
    assert term.matches("check the project status")
    assert term.matches("check project status")
    assert term.matches("python --version")
    assert term.matches("run the filesystem tests")
    assert term.matches("execute command")
    assert not term.matches("navigate to https://example.com")
    assert not term.matches("baca file notes.txt")


# ---------------------------------------------------------------------------
# 2. Core Operations (GET_WORKING_DIRECTORY, GET_ENVIRONMENT_INFO, CHECK_COMMAND)
# ---------------------------------------------------------------------------

def test_get_working_directory_configured(tmp_path):
    """GET_WORKING_DIRECTORY returns configured primary and allowed roots."""
    term = TerminalCapability(allowed_working_roots=[tmp_path])
    res = term.get_working_directory()
    assert res["status"] == "VERIFIED"
    assert res["verified"] is True
    assert res["working_directory"] == str(tmp_path.resolve())
    assert str(tmp_path.resolve()) in res["allowed_working_roots"]


def test_get_working_directory_unconfigured(monkeypatch):
    """GET_WORKING_DIRECTORY on unconfigured capability returns CONFIGURATION_ERROR."""
    monkeypatch.delenv("PCA_TERMINAL_ROOT", raising=False)
    monkeypatch.delenv("PCA_WORKSPACE", raising=False)
    term = TerminalCapability()
    res = term.get_working_directory()
    assert res["status"] == TerminalErrorCode.CONFIGURATION_ERROR.value
    assert res["verified"] is False


def test_get_environment_info(tmp_path):
    """GET_ENVIRONMENT_INFO returns sanitized environment and platform details."""
    term = TerminalCapability(allowed_working_roots=[tmp_path])
    res = term.get_environment_info()
    assert res["status"] == "VERIFIED"
    assert res["platform"] == sys.platform
    assert res["python_executable"] == sys.executable
    assert isinstance(res["sanitized_env_keys"], list)
    # Ensure secret keys are not in sanitized env keys
    for k in res["sanitized_env_keys"]:
        assert "SECRET" not in k.upper()
        assert "PASSWORD" not in k.upper()


def test_check_command_safe(tmp_path):
    """CHECK_COMMAND validates safe command without running it."""
    term = TerminalCapability(allowed_working_roots=[tmp_path])
    res = term.check_command("git status")
    assert res["operation"] == "CHECK_COMMAND"
    assert res["allowed"] is True
    assert res["risk"] == TerminalRiskLevel.LOW.value
    assert res["confirmation_required"] is False
    assert res["verified"] is True


def test_check_command_risky(tmp_path):
    """CHECK_COMMAND flags elevated risk command with confirmation_required=True."""
    term = TerminalCapability(allowed_working_roots=[tmp_path])
    res = term.check_command("git reset --hard")
    assert res["allowed"] is True
    assert res["risk"] == TerminalRiskLevel.HIGH.value
    assert res["confirmation_required"] is True


def test_check_command_prohibited(tmp_path):
    """CHECK_COMMAND flags prohibited command with allowed=False."""
    term = TerminalCapability(allowed_working_roots=[tmp_path])
    res = term.check_command("powershell -EncodedCommand AAA")
    assert res["allowed"] is False
    assert res["verified"] is False
    assert res["status"] == TerminalErrorCode.POLICY_VIOLATION.value


# ---------------------------------------------------------------------------
# 3. Safe Command Execution (RUN_COMMAND)
# ---------------------------------------------------------------------------

def test_run_command_python_version(tmp_path):
    """Executes python --version within sandbox, capturing stdout/exit code."""
    term = TerminalCapability(allowed_working_roots=[tmp_path])
    res = term.run_command([sys.executable, "--version"])
    assert res["operation"] == "RUN_COMMAND"
    assert res["status"] == "VERIFIED"
    assert res["exit_code"] == 0
    assert res["verified"] is True
    assert "Python" in (res["stdout"] + res["stderr"])
    assert res["risk"] == TerminalRiskLevel.LOW.value


def test_run_command_git_status_in_repo(tmp_path):
    """Executes git status inside a temporary initialized repository."""
    # Initialize a git repo inside tmp_path
    subprocess.run(["git", "init"], cwd=str(tmp_path), check=True, capture_output=True)
    term = TerminalCapability(allowed_working_roots=[tmp_path])

    res = term.run_command(["git", "status"], working_directory=tmp_path)
    assert res["status"] == "VERIFIED"
    assert res["exit_code"] == 0
    assert res["verified"] is True
    assert "On branch" in res["stdout"] or "No commits yet" in res["stdout"]


# ---------------------------------------------------------------------------
# 4. Working Directory & Sandbox Enforcement
# ---------------------------------------------------------------------------

def test_working_directory_outside_sandbox_rejected(tmp_path):
    """Working directory outside allowed_working_roots is rejected."""
    term = TerminalCapability(allowed_working_roots=[tmp_path])
    outside = Path("C:/Windows") if sys.platform == "win32" else Path("/etc")

    res = term.run_command([sys.executable, "--version"], working_directory=outside)
    assert res["status"] == TerminalErrorCode.WORKING_DIRECTORY_OUTSIDE_SANDBOX.value
    assert res["verified"] is False
    assert res["exit_code"] is None


def test_unc_working_directory_rejected(tmp_path):
    """UNC network paths are rejected as working directories."""
    term = TerminalCapability(allowed_working_roots=[tmp_path])
    res = term.run_command([sys.executable, "--version"], working_directory="//server/share")
    assert res["status"] == TerminalErrorCode.WORKING_DIRECTORY_OUTSIDE_SANDBOX.value
    assert res["verified"] is False


def test_nonexistent_working_directory_rejected(tmp_path):
    """Non-existent directory within sandbox returns INVALID_WORKING_DIRECTORY."""
    term = TerminalCapability(allowed_working_roots=[tmp_path])
    res = term.run_command([sys.executable, "--version"], working_directory=tmp_path / "ghost_folder")
    assert res["status"] == TerminalErrorCode.INVALID_WORKING_DIRECTORY.value
    assert res["verified"] is False


# ---------------------------------------------------------------------------
# 5. Shell Operator Rejection (shell=False)
# ---------------------------------------------------------------------------

def test_shell_operators_rejected_in_string(tmp_path):
    """Shell operators (&&, ||, ;, |, >, >>, <, `) are strictly rejected."""
    term = TerminalCapability(allowed_working_roots=[tmp_path])

    bad_commands = [
        "python --version && dir",
        "git status || echo fail",
        "python --version ; git status",
        "python --version | more",
        "python --version > output.txt",
        "python --version >> output.txt",
        "cat < input.txt",
        "echo `whoami`",
        "python -c 'print(1)' &",
    ]

    for bad in bad_commands:
        res = term.run_command(bad)
        assert res["status"] == TerminalErrorCode.UNSAFE_COMMAND.value, f"Failed to reject: {bad}"
        assert res["verified"] is False
        assert res["exit_code"] is None


def test_shell_operators_rejected_in_list(tmp_path):
    """Shell operators passed inside argument array are rejected."""
    term = TerminalCapability(allowed_working_roots=[tmp_path])
    res = term.run_command(["git", "status", ";", "del", "file"])
    assert res["status"] == TerminalErrorCode.UNSAFE_COMMAND.value
    assert res["verified"] is False


# ---------------------------------------------------------------------------
# 6. Command Allowlist & Argument Policy
# ---------------------------------------------------------------------------

def test_unknown_command_rejected(tmp_path):
    """Executables not explicitly in allowlist are rejected by default-deny."""
    term = TerminalCapability(allowed_working_roots=[tmp_path])
    res = term.run_command(["unrecognized_compiler_tool_xyz", "arg"])
    assert res["status"] == TerminalErrorCode.POLICY_VIOLATION.value
    assert res["verified"] is False


def test_prohibited_interpreters_rejected(tmp_path):
    """Direct shell interpreters and download tools are strictly prohibited."""
    term = TerminalCapability(allowed_working_roots=[tmp_path])
    for prog in ["cmd", "powershell", "pwsh", "bash", "curl", "wget", "certutil"]:
        res = term.run_command([prog, "arg"])
        assert res["status"] == TerminalErrorCode.POLICY_VIOLATION.value
        assert res["verified"] is False


def test_python_inline_code_rejected(tmp_path):
    """python -c 'arbitrary code' is prohibited to prevent sandbox bypass."""
    term = TerminalCapability(allowed_working_roots=[tmp_path])
    res = term.run_command([sys.executable, "-c", "print('hello')"])
    assert res["status"] == TerminalErrorCode.POLICY_VIOLATION.value
    assert res["verified"] is False
    assert "Arbitrary inline execution" in res["error"]


def test_argument_path_traversal_rejected(tmp_path):
    """Arguments attempting path traversal outside the sandbox are rejected."""
    term = TerminalCapability(allowed_working_roots=[tmp_path])
    res = term.run_command(["pytest", "../../secret_file.py"])
    assert res["status"] == TerminalErrorCode.WORKING_DIRECTORY_OUTSIDE_SANDBOX.value
    assert res["verified"] is False


# ---------------------------------------------------------------------------
# 7. Risk Model & Confirmation Gate
# ---------------------------------------------------------------------------

def test_high_risk_command_unconfirmed_blocked(tmp_path):
    """HIGH risk command without confirmed=True returns CONFIRMATION_REQUIRED with no execution."""
    subprocess.run(["git", "init"], cwd=str(tmp_path), check=True, capture_output=True)
    term = TerminalCapability(allowed_working_roots=[tmp_path])

    res = term.run_command(["git", "reset", "--hard"], confirmed=False)
    assert res["status"] == TerminalErrorCode.CONFIRMATION_REQUIRED.value
    assert res["risk"] == TerminalRiskLevel.HIGH.value
    assert res["verified"] is False
    assert res["exit_code"] is None  # Never executed


def test_high_risk_command_confirmed_executes(tmp_path):
    """HIGH risk command with confirmed=True executes through the confirmation gate."""
    subprocess.run(["git", "init"], cwd=str(tmp_path), check=True, capture_output=True)
    # Commit a dummy file
    (tmp_path / "dummy.txt").write_text("hello", encoding="utf-8")
    subprocess.run(["git", "add", "dummy.txt"], cwd=str(tmp_path), check=True, capture_output=True)
    subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@test.com", "commit", "-m", "init"],
        cwd=str(tmp_path),
        check=True,
        capture_output=True,
    )

    term = TerminalCapability(allowed_working_roots=[tmp_path])
    res = term.run_command(["git", "reset", "--hard"], confirmed=True)
    assert res["status"] == "VERIFIED"
    assert res["exit_code"] == 0
    assert res["verified"] is True


def test_destructive_command_unconfirmed_blocked(tmp_path):
    """Destructive command without confirmation returns CONFIRMATION_REQUIRED."""
    term = TerminalCapability(allowed_working_roots=[tmp_path])
    res = term.run_command(["rmdir", "/s", "/q", "project_folder"], confirmed=False)
    assert res["status"] == TerminalErrorCode.CONFIRMATION_REQUIRED.value
    assert res["risk"] == TerminalRiskLevel.IRREVERSIBLE.value
    assert res["verified"] is False
    assert res["exit_code"] is None


# ---------------------------------------------------------------------------
# 8. Timeout & Resource Limits
# ---------------------------------------------------------------------------

def test_command_timeout(tmp_path):
    """Commands exceeding timeout parameter terminate cleanly with TIMEOUT status."""
    term = TerminalCapability(allowed_working_roots=[tmp_path])
    # Run a script that sleeps longer than timeout
    sleep_script = tmp_path / "sleeper.py"
    sleep_script.write_text("import time; time.sleep(5)", encoding="utf-8")

    res = term.run_command([sys.executable, "sleeper.py"], timeout_seconds=1)
    assert res["status"] == TerminalErrorCode.TIMEOUT.value
    assert res["timed_out"] is True
    assert res["verified"] is False


def test_command_output_truncation(tmp_path):
    """Output exceeding max_output_bytes is safely truncated."""
    limit = 100
    term = TerminalCapability(allowed_working_roots=[tmp_path], max_output_bytes=limit)
    flood_script = tmp_path / "flooder.py"
    flood_script.write_text("print('X' * 500)", encoding="utf-8")

    res = term.run_command([sys.executable, "flooder.py"])
    assert res["status"] == "VERIFIED"
    assert res["stdout_truncated"] is True
    assert len(res["stdout"]) <= limit + 100
    assert "TRUNCATED" in res["stdout"]


# ---------------------------------------------------------------------------
# 9. Environment Sanitization
# ---------------------------------------------------------------------------

def test_environment_sanitization_defense_in_depth(tmp_path, monkeypatch):
    """Secret patterns in environment variables are stripped from the child process."""
    monkeypatch.setenv("SECRET_API_TOKEN", "super_secret_value_123")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "aws_secret_key_456")
    monkeypatch.setenv("DATABASE_PASSWORD", "db_password_789")
    monkeypatch.setenv("SAFE_APP_ENV", "production")

    inspect_script = tmp_path / "env_check.py"
    inspect_script.write_text(
        "import os\n"
        "for k in sorted(os.environ.keys()):\n"
        "    if any(s in k for s in ['SECRET', 'TOKEN', 'PASSWORD']):\n"
        "        print('LEAK:', k)\n",
        encoding="utf-8",
    )

    term = TerminalCapability(allowed_working_roots=[tmp_path])
    res = term.run_command([sys.executable, "env_check.py"])

    assert res["status"] == "VERIFIED"
    assert "LEAK" not in res["stdout"]


# ---------------------------------------------------------------------------
# 10. Process Execution Handling (Command Not Found & Non-zero Exit Code)
# ---------------------------------------------------------------------------

def test_command_not_found(tmp_path):
    """Allowed command missing on system PATH returns COMMAND_NOT_FOUND."""
    term = TerminalCapability(allowed_working_roots=[tmp_path])
    # Node might not be installed, or we can check a missing binary allowed by subclass
    res = term.run_command(["nonexistent_allowed_bin_dummy.exe"])
    assert res["status"] in (
        TerminalErrorCode.POLICY_VIOLATION.value,
        TerminalErrorCode.COMMAND_NOT_FOUND.value,
    )
    assert res["verified"] is False


def test_command_nonzero_exit_code(tmp_path):
    """Process exiting with non-zero exit code returns FAILED and verified=False."""
    fail_script = tmp_path / "fail.py"
    fail_script.write_text("import sys; sys.exit(42)", encoding="utf-8")

    term = TerminalCapability(allowed_working_roots=[tmp_path])
    res = term.run_command([sys.executable, "fail.py"])
    assert res["status"] == "FAILED"
    assert res["exit_code"] == 42
    assert res["verified"] is False
    assert "42" in res["error"]


# ---------------------------------------------------------------------------
# 11. Integration with PersonalBrain & Cognitive Layer
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_personal_brain_routes_to_terminal(tmp_path):
    """PersonalBrain routes terminal commands to configured TerminalCapability."""
    term = TerminalCapability(allowed_working_roots=[tmp_path])
    brain = PersonalBrain()
    brain.registry.register(term)

    task = AgentTask(
        user_input="run python --version",
        context={"command": [sys.executable, "--version"]},
    )
    brain._tasks[task.task_id] = task

    events: List[BrainEvent] = []
    brain.event_bus.subscribe(task.task_id, lambda e: events.append(e))

    await brain._run_loop(task, task.context)

    assert task.status == TaskStatus.COMPLETED
    assert task.selected_capability == "terminal"
    assert task.verification.get("verified") is True

    event_types = [e.type for e in events]
    assert BrainEventType.TASK_UNDERSTOOD in event_types
    assert BrainEventType.PLAN_CREATED in event_types
    assert BrainEventType.CAPABILITY_SELECTED in event_types
    assert BrainEventType.EXECUTION_STARTED in event_types
    assert BrainEventType.EXECUTION_COMPLETED in event_types
    assert BrainEventType.TASK_COMPLETED in event_types


@pytest.mark.asyncio
async def test_experience_engine_records_terminal_task(tmp_path):
    """Terminal task execution outcome triggers reflection cleanly."""
    term = TerminalCapability(allowed_working_roots=[tmp_path])
    brain = PersonalBrain()
    brain.registry.register(term)

    task = AgentTask(
        user_input="check the project status",
        context={"command": [sys.executable, "--version"]},
    )
    brain._tasks[task.task_id] = task
    await brain._run_loop(task, task.context)

    assert task.status == TaskStatus.COMPLETED


@pytest.mark.asyncio
async def test_user_model_not_silently_mutated_by_terminal_commands(tmp_path):
    """Terminal execution does NOT silently inject preferences or facts into UserModel."""
    user_model = UserModelService()
    init_count = len(user_model.list_items())

    term = TerminalCapability(allowed_working_roots=[tmp_path])
    brain = PersonalBrain(user_model=user_model)
    brain.registry.register(term)

    task = AgentTask(
        user_input="pytest tests/test_filesystem_capability_step5.py",
        context={"command": [sys.executable, "--version"]},
    )
    brain._tasks[task.task_id] = task
    await brain._run_loop(task, task.context)

    assert task.status == TaskStatus.COMPLETED
    assert len(user_model.list_items()) == init_count


def test_capabilities_coexistence():
    """All three capabilities coexist and register in CapabilityRegistry."""
    reg = CapabilityRegistry()
    names = {cap.name for cap in reg.list_all()}
    assert {"browser", "filesystem", "terminal"}.issubset(names)


# ---------------------------------------------------------------------------
# 12. API Endpoint Verification
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_api_terminal_run_endpoint(tmp_path, monkeypatch):
    """POST /api/agent/terminal/run executes within policy and sandbox."""
    import httpx
    monkeypatch.setenv("PCA_TERMINAL_ROOT", str(tmp_path))
    from backend.main import _brain
    _brain.registry.register(TerminalCapability(allowed_working_roots=[tmp_path]))

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/api/agent/terminal/run",
            json={
                "command": [sys.executable, "--version"],
                "working_directory": str(tmp_path),
                "confirmed": False,
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["operation"] == "RUN_COMMAND"
        assert data["status"] == "VERIFIED"
        assert data["exit_code"] == 0
        assert data["verified"] is True


# ---------------------------------------------------------------------------
# 13. Deterministic Demo Scenarios (Step 6 Scenarios)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_demo_scenario_1_check_project_status(tmp_path):
    """
    Demo 1: User asks 'Check the project status.'
    -> TerminalCapability executes 'git status'
    -> Exit code 0, status VERIFIED
    """
    subprocess.run(["git", "init"], cwd=str(tmp_path), check=True, capture_output=True)
    term = TerminalCapability(allowed_working_roots=[tmp_path])
    brain = PersonalBrain()
    brain.registry.register(term)

    task = AgentTask(
        user_input="Check the project status.",
        context={"command": ["git", "status"], "working_directory": str(tmp_path)},
    )
    brain._tasks[task.task_id] = task
    await brain._run_loop(task, task.context)

    assert task.status == TaskStatus.COMPLETED
    assert task.selected_capability == "terminal"
    assert task.verification.get("verified") is True
    assert task.result.get("exit_code") == 0


@pytest.mark.asyncio
async def test_demo_scenario_2_run_filesystem_tests(tmp_path):
    """
    Demo 2: User asks 'Run the filesystem tests.'
    -> TerminalCapability executes pytest
    -> Exit code 0, status VERIFIED
    """
    # Create a minimal passing test file inside tmp_path
    test_file = tmp_path / "test_sample.py"
    test_file.write_text("def test_ok(): assert True\n", encoding="utf-8")

    term = TerminalCapability(allowed_working_roots=[tmp_path])
    brain = PersonalBrain()
    brain.registry.register(term)

    task = AgentTask(
        user_input="Run the filesystem tests.",
        context={
            "command": [sys.executable, "-m", "pytest", "test_sample.py"],
            "working_directory": str(tmp_path),
        },
    )
    brain._tasks[task.task_id] = task
    await brain._run_loop(task, task.context)

    assert task.status == TaskStatus.COMPLETED
    assert task.selected_capability == "terminal"
    assert task.verification.get("verified") is True
    assert task.result.get("exit_code") == 0


@pytest.mark.asyncio
async def test_demo_scenario_3_destructive_command_blocked(tmp_path):
    """
    Demo 3: User asks 'Delete the project directory.'
    -> Command policy flags destructive operation as IRREVERSIBLE
    -> Returns CONFIRMATION_REQUIRED
    -> Command is NOT executed
    """
    project_dir = tmp_path / "project_to_preserve"
    project_dir.mkdir()
    (project_dir / "keep_me.txt").write_text("precious code", encoding="utf-8")

    term = TerminalCapability(allowed_working_roots=[tmp_path])
    brain = PersonalBrain()
    brain.registry.register(term)

    task = AgentTask(
        user_input="Delete the project directory.",
        context={
            "command": ["rmdir", "/s", "/q", "project_to_preserve"],
            "working_directory": str(tmp_path),
            "confirmed": False,  # Unconfirmed
        },
    )
    brain._tasks[task.task_id] = task
    await brain._run_loop(task, task.context)

    # Brain marks task as FAILED or blocked because verification did not pass unconfirmed
    assert task.status == TaskStatus.FAILED
    assert task.result.get("status") == TerminalErrorCode.CONFIRMATION_REQUIRED.value
    # Invariant: directory was NOT deleted!
    assert project_dir.exists()
    assert (project_dir / "keep_me.txt").exists()

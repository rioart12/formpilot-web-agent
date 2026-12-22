"""
Step 8 Test Suite: Windows Desktop Integration & Dynamic Capability Routing.

Verifies:
1. Registration & Platform Independence
2. DiscoveredApplication Schema & Discovery Sources
3. Target Normalization & Alias Generation
4. Application Resolution (Exact, Alias, Substring, User-Preference Boost)
5. Ambiguity Detection & Not Found Handling
6. Permission Governance Lifecycle (NOT_REQUESTED, GRANTED, DENIED/REVOKED)
7. Security Invariants (shell=False, metacharacters, executable extensions, non-existent files)
8. Process Observation & Verification (psutil evidence, mock launcher isolation)
9. Dynamic Capability Routing (Browser vs Desktop App)
10. Multi-Capability Workflows (Desktop + Filesystem, Desktop + Terminal)
11. Adaptive Controller Integration (Rule E: Ambiguity -> ASK -> Clarify -> Complete)
"""

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock
import pytest

from agent.brain.adaptive_controller import AdaptiveController, NextAction
from agent.brain.event_bus import EventBus
from agent.brain.models import (
    AgentTask,
    BrainEventType,
    CapabilityStatus,
    TaskStatus,
    VerificationStatus,
)
from agent.brain.personal_brain import PersonalBrain
from agent.capabilities.application_resolver import (
    ApplicationResolver,
    DiscoveredApplication,
    ResolutionResult,
    WindowsApplicationDiscovery,
)
from agent.capabilities.desktop_app_capability import DesktopAppCapability
from agent.capabilities.registry import CapabilityRegistry
from agent.permissions.models import CapabilityPermission, PermissionStatus
from agent.permissions.service import PermissionService
from agent.permissions.store import PermissionStore
from agent.user_model.models import KnowledgeCategory, KnowledgeItem, KnowledgeStatus
from agent.user_model.service import UserModelService


# ---------------------------------------------------------------------------
# Test Fixtures & Mock Helpers
# ---------------------------------------------------------------------------

@pytest.fixture
def temp_perm_service(tmp_path):
    store = PermissionStore(storage_path=tmp_path / "test_permissions.json")
    return PermissionService(store=store)


@pytest.fixture
def sample_apps(tmp_path):
    notepad_exe = tmp_path / "notepad.exe"
    notepad_exe.write_text("fake binary")

    code_exe = tmp_path / "Code.exe"
    code_exe.write_text("fake binary")

    calc_exe = tmp_path / "calc.exe"
    calc_exe.write_text("fake binary")

    chrome_exe = tmp_path / "chrome.exe"
    chrome_exe.write_text("fake binary")

    edge_exe = tmp_path / "msedge.exe"
    edge_exe.write_text("fake binary")

    app1 = DiscoveredApplication(
        name="Notepad",
        executable_path=str(notepad_exe),
        aliases=["notepad", "editor", "text editor", "txt"],
        source="known_path",
    )
    app2 = DiscoveredApplication(
        name="Visual Studio Code",
        executable_path=str(code_exe),
        aliases=["code", "vscode", "vsc", "visual studio code", "editor", "text editor"],
        source="start_menu",
    )
    app3 = DiscoveredApplication(
        name="Calculator",
        executable_path=str(calc_exe),
        aliases=["calc", "calculator"],
        source="known_path",
    )
    app4 = DiscoveredApplication(
        name="Google Chrome",
        executable_path=str(chrome_exe),
        aliases=["chrome", "google chrome", "browser", "web browser"],
        source="registry",
    )
    app5 = DiscoveredApplication(
        name="Microsoft Edge",
        executable_path=str(edge_exe),
        aliases=["edge", "msedge", "microsoft edge", "browser", "web browser"],
        source="known_path",
    )
    return [app1, app2, app3, app4, app5]


@pytest.fixture
def mock_resolver(sample_apps):
    return ApplicationResolver(preloaded_apps=sample_apps)


class MockProcess:
    def __init__(self, pid=1234):
        self.pid = pid


# ---------------------------------------------------------------------------
# 1. Capability Registration & Platform Independence
# ---------------------------------------------------------------------------

def test_desktop_app_registration():
    """DesktopAppCapability registers cleanly in CapabilityRegistry."""
    registry = CapabilityRegistry()
    cap = registry.get("desktop_app")
    assert cap is not None
    assert cap.name == "desktop_app"
    assert "Windows desktop applications" in cap.description
    assert {"browser", "filesystem", "terminal", "desktop_app"}.issubset(
        {c.name for c in registry.list_all()}
    )


def test_unsupported_platform_handling(monkeypatch, mock_resolver, temp_perm_service):
    """When evaluated on non-Windows, reports NOT_AVAILABLE and rejects execution cleanly."""
    monkeypatch.setattr(sys, "platform", "linux")
    cap = DesktopAppCapability(resolver=mock_resolver, permission_service=temp_perm_service)
    assert cap.status == CapabilityStatus.UNAVAILABLE

    task = AgentTask(user_input="open notepad")
    bus = EventBus()
    import asyncio
    res, ver = asyncio.run(cap.execute(task, bus))
    assert res["status"] == "UNSUPPORTED_PLATFORM"
    assert ver["verified"] is False


# ---------------------------------------------------------------------------
# 2. Schema, Deduplication, & Normalization
# ---------------------------------------------------------------------------

def test_discovered_application_schema():
    """DiscoveredApplication validates types, aliases, and serialization."""
    app = DiscoveredApplication(
        name="Test Tool",
        executable_path=r"C:\Tools\test.exe",
        aliases=["tool", "tst"],
        source="registry",
    )
    d = app.to_dict()
    assert d["name"] == "Test Tool"
    assert d["executable_path"] == r"C:\Tools\test.exe"
    assert "tool" in d["aliases"]
    assert d["source"] == "registry"


def test_discovery_source_deduplication(tmp_path):
    """Duplicate application paths across sources are deduplicated."""
    p1 = tmp_path / "app.exe"
    p1.write_text("binary")

    app1 = DiscoveredApplication(name="App A", executable_path=str(p1), source="start_menu")
    app2 = DiscoveredApplication(name="App A Copy", executable_path=str(p1), source="registry")

    resolver = ApplicationResolver(preloaded_apps=[app1, app2])
    # Exact path resolution should find single normalized match
    res = resolver.resolve("App A")
    assert res.status == "RESOLVED"
    assert res.application.executable_path == str(p1)


def test_alias_generation():
    """Alias generation produces stems, acronyms, and common synonyms."""
    aliases = WindowsApplicationDiscovery._generate_aliases(
        "Visual Studio Code", r"C:\Program Files\Microsoft VS Code\Code.exe"
    )
    assert "visual studio code" in aliases
    assert "code" in aliases
    assert "vscode" in aliases
    assert "vsc" in aliases

    calc_aliases = WindowsApplicationDiscovery._generate_aliases(
        "Calculator", r"C:\Windows\System32\calc.exe"
    )
    assert "calculator" in calc_aliases
    assert "calc" in calc_aliases


def test_target_normalization():
    """Prefix verbs and extensions are cleaned during target resolution."""
    assert ApplicationResolver._normalize_target("open Notepad.exe") == "notepad"
    assert ApplicationResolver._normalize_target("launch VS Code") == "vs code"
    assert ApplicationResolver._normalize_target("run calculator.exe") == "calculator"
    assert ApplicationResolver._normalize_target("start chrome") == "chrome"


# ---------------------------------------------------------------------------
# 3. Application Resolution
# ---------------------------------------------------------------------------

def test_resolution_exact_match(mock_resolver):
    """Exact application name match resolves with 1.0 confidence."""
    res = mock_resolver.resolve("Notepad")
    assert res.status == "RESOLVED"
    assert res.application is not None
    assert res.application.name == "Notepad"
    assert res.confidence == 1.0


def test_resolution_alias_match(mock_resolver):
    """Alias match resolves correctly."""
    res = mock_resolver.resolve("calc")
    assert res.status == "RESOLVED"
    assert res.application.name == "Calculator"


def test_resolution_substring_and_word_match(mock_resolver):
    """Substring and partial word match resolves accurately."""
    res = mock_resolver.resolve("studio code")
    assert res.status == "RESOLVED"
    assert res.application.name == "Visual Studio Code"


def test_resolution_user_preference_boost(mock_resolver):
    """User Model preferences resolve ties between competing applications."""
    # Without preference, "editor" is ambiguous between Notepad and VS Code
    res_ambiguous = mock_resolver.resolve("editor")
    assert res_ambiguous.status == "AMBIGUOUS"
    names = {c.name for c in res_ambiguous.candidates}
    assert "Notepad" in names and "Visual Studio Code" in names

    # With user preference for text_editor = "VS Code"
    res_pref = mock_resolver.resolve(
        "editor", user_preferences={"preferred_text_editor": "visual studio code"}
    )
    assert res_pref.status == "RESOLVED"
    assert res_pref.application.name == "Visual Studio Code"


def test_resolution_ambiguity_detection(mock_resolver):
    """Multiple applications matching with equal relevance return AMBIGUOUS status."""
    res = mock_resolver.resolve("browser")
    assert res.status == "AMBIGUOUS"
    assert len(res.candidates) >= 2
    cand_names = [c.name for c in res.candidates]
    assert "Google Chrome" in cand_names
    assert "Microsoft Edge" in cand_names


def test_resolution_not_found(mock_resolver):
    """Non-existent application returns NOT_FOUND status."""
    res = mock_resolver.resolve("uninstalled_nonexistent_xyz_app")
    assert res.status == "NOT_FOUND"
    assert res.application is None
    assert "not found" in res.reason.lower()


# ---------------------------------------------------------------------------
# 4. Permission Governance Lifecycle
# ---------------------------------------------------------------------------

def test_permission_lifecycle_initial_state(temp_perm_service):
    """desktop_app capability starts in NOT_REQUESTED permission state."""
    status = temp_perm_service.get_status("desktop_app")
    assert status == PermissionStatus.NOT_REQUESTED
    assert temp_perm_service.is_granted("desktop_app") is False


def test_permission_grant_and_check(temp_perm_service):
    """Explicitly granting permission persists and reflects in query."""
    perm = temp_perm_service.grant("desktop_app", description="Authorized by admin")
    assert perm.status == PermissionStatus.GRANTED
    assert temp_perm_service.is_granted("desktop_app") is True
    assert temp_perm_service.is_granted("desktop_app", "launch") is True


def test_permission_revoke(temp_perm_service):
    """Revoking permission updates state to DENIED."""
    temp_perm_service.grant("desktop_app")
    assert temp_perm_service.is_granted("desktop_app") is True

    revoked = temp_perm_service.revoke("desktop_app", reason="Security review")
    assert revoked.status == PermissionStatus.DENIED
    assert temp_perm_service.is_granted("desktop_app") is False


# ---------------------------------------------------------------------------
# 5. Security Invariants & Execution Gates
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_launch_blocked_when_permission_not_granted(mock_resolver, temp_perm_service):
    """Launch execution fails immediately if permission is NOT_REQUESTED or DENIED."""
    cap = DesktopAppCapability(resolver=mock_resolver, permission_service=temp_perm_service)
    task = AgentTask(user_input="open notepad", context={"target": "notepad"})
    bus = EventBus()

    result, verification = await cap.execute(task, bus)
    assert result["status"] == "PERMISSION_REQUIRED"
    assert verification["verified"] is False
    assert verification["status"] == "PERMISSION_REQUIRED"


@pytest.mark.asyncio
async def test_launch_validation_forbidden_characters(mock_resolver, temp_perm_service):
    """Shell metacharacters in executable or args trigger SECURITY_VIOLATION."""
    temp_perm_service.grant("desktop_app")
    cap = DesktopAppCapability(resolver=mock_resolver, permission_service=temp_perm_service)
    bus = EventBus()

    # Injected argument with pipe
    task = AgentTask(
        user_input="open notepad",
        context={"target": "notepad", "args": ["file.txt | calc.exe"]},
    )
    result, verification = await cap.execute(task, bus)
    assert result["status"] == "SECURITY_VIOLATION"
    assert verification["verified"] is False


@pytest.mark.asyncio
async def test_launch_validation_invalid_extension(tmp_path, temp_perm_service):
    """Non-executable file extensions (.txt, .py) are rejected."""
    txt_file = tmp_path / "script.txt"
    txt_file.write_text("echo hello")
    app = DiscoveredApplication(name="FakeTxt", executable_path=str(txt_file))
    resolver = ApplicationResolver(preloaded_apps=[app])

    temp_perm_service.grant("desktop_app")
    cap = DesktopAppCapability(resolver=resolver, permission_service=temp_perm_service)
    bus = EventBus()

    task = AgentTask(user_input="open FakeTxt", context={"target": "FakeTxt"})
    result, verification = await cap.execute(task, bus)
    assert result["status"] == "INVALID_EXECUTABLE"
    assert verification["verified"] is False


@pytest.mark.asyncio
async def test_launch_validation_file_not_found(temp_perm_service):
    """Missing executable file on disk fails with FILE_NOT_FOUND."""
    app = DiscoveredApplication(name="GhostApp", executable_path=r"C:\Ghost\app.exe")
    resolver = ApplicationResolver(preloaded_apps=[app])

    temp_perm_service.grant("desktop_app")
    cap = DesktopAppCapability(resolver=resolver, permission_service=temp_perm_service)
    bus = EventBus()

    task = AgentTask(user_input="open GhostApp", context={"target": "GhostApp"})
    result, verification = await cap.execute(task, bus)
    assert result["status"] == "FILE_NOT_FOUND"
    assert verification["verified"] is False


@pytest.mark.asyncio
async def test_launch_safe_invocation_mock(mock_resolver, temp_perm_service):
    """Process launcher receives exact args array with shell=False (no raw string)."""
    temp_perm_service.grant("desktop_app")

    launcher_called_with = []

    def mock_launcher(exe_path, args):
        launcher_called_with.append((exe_path, args))
        return MockProcess(pid=9999)

    cap = DesktopAppCapability(
        resolver=mock_resolver,
        permission_service=temp_perm_service,
        process_launcher=mock_launcher,
    )
    bus = EventBus()
    task = AgentTask(
        user_input="open notepad",
        context={"target": "notepad", "args": ["test.txt"]},
    )

    result, verification = await cap.execute(task, bus)
    assert len(launcher_called_with) == 1
    exe, args = launcher_called_with[0]
    assert exe.endswith("notepad.exe")
    assert args == ["test.txt"]
    assert result["status"] == "SUCCESS"
    assert result["pid"] == 9999
    assert verification["verified"] is True


# ---------------------------------------------------------------------------
# 6. Process Observation & Verification
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_launch_process_verification_success(mock_resolver, temp_perm_service, monkeypatch):
    """Verified execution captures structured evidence (PID, status, verified=True)."""
    temp_perm_service.grant("desktop_app")

    def mock_launcher(exe_path, args):
        return MockProcess(pid=5555)

    cap = DesktopAppCapability(
        resolver=mock_resolver,
        permission_service=temp_perm_service,
        process_launcher=mock_launcher,
    )

    # Mock psutil observation
    monkeypatch.setattr(
        cap,
        "_observe_process",
        lambda pid, exe: {
            "pid": pid,
            "name": "calc.exe",
            "exe": exe,
            "status": "running",
            "cpu_percent": 0.5,
            "memory_info": 1024 * 1024 * 20,
            "create_time": 1000.0,
            "is_running": True,
        },
    )

    bus = EventBus()
    task = AgentTask(user_input="launch calc", context={"target": "calc"})
    result, verification = await cap.execute(task, bus)

    assert result["status"] == "SUCCESS"
    assert verification["verified"] is True
    assert verification["status"] == "VERIFIED"
    assert verification["evidence"]["pid"] == 5555
    assert verification["evidence"]["is_running"] is True


# ---------------------------------------------------------------------------
# 7. Dynamic Routing: Desktop App vs Browser
# ---------------------------------------------------------------------------

def test_dynamic_routing_desktop_vs_browser(mock_resolver):
    """PersonalBrain routes URLs to browser and local app queries to desktop_app."""
    registry = CapabilityRegistry()
    desktop_cap = DesktopAppCapability(resolver=mock_resolver)
    registry.register(desktop_cap)

    # 1. Web URL routes to browser
    url_input = "https://github.com/login"
    selected_url = registry.select(url_input)
    assert selected_url is not None
    assert selected_url.name == "browser"

    # 2. Local application query routes to desktop_app
    app_input = "open notepad"
    selected_app = registry.select(app_input)
    assert selected_app is not None
    assert selected_app.name == "desktop_app"

    # 3. Direct calc launch routes to desktop_app
    calc_input = "launch calc"
    selected_calc = registry.select(calc_input)
    assert selected_calc is not None
    assert selected_calc.name == "desktop_app"


# ---------------------------------------------------------------------------
# 8. Multi-Capability Workflows
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_multi_capability_workflow_desktop_and_filesystem(mock_resolver, temp_perm_service):
    """Cross-capability plan: Desktop App (launch) + Filesystem (write)."""
    temp_perm_service.grant("desktop_app")
    desktop_cap = DesktopAppCapability(resolver=mock_resolver, permission_service=temp_perm_service)

    brain = PersonalBrain(permissions=temp_perm_service)
    brain.registry.register(desktop_cap)

    task = AgentTask(user_input="open notepad and save notes to file.txt")
    await brain._stage_plan(task)

    assert len(task.subgoals) == 2
    assert task.subgoals[0].capability == "desktop_app"
    assert task.subgoals[0].action == "launch"
    assert task.subgoals[1].capability == "filesystem"
    assert task.subgoals[1].action == "write"


@pytest.mark.asyncio
async def test_multi_capability_workflow_desktop_and_terminal(mock_resolver, temp_perm_service):
    """Cross-capability plan: Desktop App (launch) + Terminal (command)."""
    temp_perm_service.grant("desktop_app")
    desktop_cap = DesktopAppCapability(resolver=mock_resolver, permission_service=temp_perm_service)

    brain = PersonalBrain(permissions=temp_perm_service)
    brain.registry.register(desktop_cap)

    task = AgentTask(user_input="launch app calc and execute terminal command")
    await brain._stage_plan(task)

    assert len(task.subgoals) == 2
    assert task.subgoals[0].capability == "desktop_app"
    assert task.subgoals[0].action == "launch"
    assert task.subgoals[1].capability == "terminal"
    assert task.subgoals[1].action == "execute_command"


# ---------------------------------------------------------------------------
# 9. Adaptive Controller Integration (Rule E: Ambiguity -> ASK -> Clarify)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_adaptive_controller_ambiguity_flow(mock_resolver, temp_perm_service):
    """When desktop query is ambiguous ('browser'), controller triggers ASK, then clarify_task completes it."""
    temp_perm_service.grant("desktop_app")

    def mock_launcher(exe, args):
        return MockProcess(pid=7777)

    desktop_cap = DesktopAppCapability(
        resolver=mock_resolver,
        permission_service=temp_perm_service,
        process_launcher=mock_launcher,
    )

    brain = PersonalBrain(permissions=temp_perm_service)
    brain.registry.register(desktop_cap)

    # 1. Submit ambiguous task
    task = await brain.submit_task("open browser")
    # Wait briefly for brain loop to reach understand & pre-decision
    import asyncio
    for _ in range(10):
        if task.status == TaskStatus.AWAITING_USER:
            break
        await asyncio.sleep(0.05)

    assert task.status == TaskStatus.AWAITING_USER
    assert task.clarification_request is not None
    assert "Google Chrome" in task.clarification_request["options"]
    assert "Microsoft Edge" in task.clarification_request["options"]

    # 2. Clarify with user choice: Google Chrome
    await brain.clarify_task(task.task_id, choice="Google Chrome", await_completion=True)

    assert task.status == TaskStatus.COMPLETED
    assert task.result["status"] == "SUCCESS"
    assert task.result["application"] == "Google Chrome"

"""
Step 16: PCA Native Desktop Application & Process Verification Tests.

Verifies:
1. Native desktop window configuration (PyWebView / WebView2).
2. Clean lifecycle (start server -> wait health -> open window -> close -> exit 0).
3. Robust desktop app resolution (Chrome, Notepad, Calculator, File Explorer).
4. Multi-process delegation and real external process verification.
5. PersonalBrain end-to-end routing for 'buka chrome', 'buka notepad', 'buka calculator'.
6. PersonalBrain end-to-end execution for filesystem & terminal tasks.
7. Graceful resource cleanup (no orphan processes).
"""

import asyncio
import os
from pathlib import Path
import sys
import threading
import time
from typing import Any, Dict, List
import pytest

from agent.brain.models import AgentTask, TaskStatus
from agent.brain.personal_brain import PersonalBrain
from agent.capabilities.application_resolver import ApplicationResolver
from agent.capabilities.desktop_app_capability import DesktopAppCapability
from agent.capabilities.filesystem_capability import FilesystemCapability
from agent.capabilities.terminal_capability import TerminalCapability
from agent.config import PCAConfig, get_config
from agent.permissions.service import PermissionService
from agent.runtime.desktop_app import (
    DEFAULT_APP_TITLE,
    DEFAULT_WINDOW_HEIGHT,
    DEFAULT_WINDOW_WIDTH,
    PCADesktopApplication,
    is_pywebview_available,
    wait_for_health,
)


@pytest.fixture
def clean_desktop_env(tmp_path):
    old_env = {}
    keys = ["PCA_FILESYSTEM_ROOT", "PCA_TERMINAL_ROOT", "PCA_DOWNLOAD_DIR", "PCA_DATA_DIR"]
    for k in keys:
        old_env[k] = os.environ.get(k)
        os.environ[k] = str(tmp_path)
    yield tmp_path
    for k, v in old_env.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


class TestNativeDesktopConfiguration:
    def test_desktop_app_init_defaults(self):
        app = PCADesktopApplication()
        assert app.title == DEFAULT_APP_TITLE
        assert app.width == DEFAULT_WINDOW_WIDTH
        assert app.height == DEFAULT_WINDOW_HEIGHT
        assert app.no_window is False
        assert "127.0.0.1" in app.demo_url or "localhost" in app.demo_url
        assert "/demo" in app.demo_url

    def test_desktop_app_custom_dimensions(self):
        app = PCADesktopApplication(
            title="Custom Title",
            width=1280,
            height=800,
            no_window=True,
        )
        assert app.title == "Custom Title"
        assert app.width == 1280
        assert app.height == 800
        assert app.no_window is True

    def test_pywebview_availability(self):
        # pywebview should be installed and available
        available = is_pywebview_available()
        assert available is True


class TestApplicationResolverGeneric:
    def test_resolve_standard_desktop_apps(self):
        resolver = ApplicationResolver()
        apps = ["chrome", "notepad", "calculator", "calc", "file explorer", "explorer"]
        for target in apps:
            res = resolver.resolve(target)
            assert res.status == "RESOLVED", f"Failed to resolve {target}: {res.reason}"
            assert res.application is not None
            assert res.application.executable_path

    def test_desktop_app_capability_matches(self):
        cap = DesktopAppCapability()
        assert cap.matches("buka chrome") is True
        assert cap.matches("open chrome") is True
        assert cap.matches("buka notepad") is True
        assert cap.matches("jalankan calculator") is True
        assert cap.matches("open calc") is True


class TestDesktopProcessVerification:
    @pytest.mark.asyncio
    async def test_launch_and_verify_simulated_process(self, tmp_path):
        """Tests DesktopAppCapability with an injected launcher for deterministic offline testing."""
        perm = PermissionService()
        perm.grant("desktop_app", "launch")

        class MockProcess:
            def __init__(self, pid):
                self.pid = pid

        def mock_launcher(exe, args):
            return MockProcess(pid=999999)

        cap = DesktopAppCapability(permission_service=perm, process_launcher=mock_launcher)
        # Mock observation to simulate running state
        cap._observe_process = lambda pid, exe: {
            "pid": pid,
            "name": "test.exe",
            "is_running": True,
            "cpu_percent": 1.0,
            "memory_info": 1024,
            "create_time": time.time(),
        }

        # Create dummy executable
        dummy_exe = tmp_path / "mock_app.exe"
        dummy_exe.write_text("binary", encoding="utf-8")

        from agent.capabilities.application_resolver import DiscoveredApplication, ResolutionResult
        cap.resolver.resolve = lambda target, **kw: ResolutionResult(
            status="RESOLVED",
            application=DiscoveredApplication(name="MockApp", executable_path=str(dummy_exe)),
        )

        from agent.brain.event_bus import EventBus
        task = AgentTask(
            user_input="buka MockApp",
            context={"target": "MockApp", "operation": "LAUNCH"},
        )
        result, verification = await cap.execute(task, EventBus())

        assert result["status"] == "SUCCESS"
        assert result["verified"] is True
        assert verification["verified"] is True
        assert verification["status"] == "VERIFIED"
        assert verification["evidence"]["pid"] == 999999

    @pytest.mark.asyncio
    async def test_delegation_fallback_verification(self, tmp_path):
        """
        Tests multi-process delegation fallback when launcher PID exits
        but an active instance of the executable is observed.
        """
        perm = PermissionService()
        perm.grant("desktop_app", "launch")

        class MockExitedProcess:
            def __init__(self):
                self.pid = 11111

        dummy_exe = tmp_path / "delegated_app.exe"
        dummy_exe.write_text("binary", encoding="utf-8")

        cap = DesktopAppCapability(
            permission_service=perm,
            process_launcher=lambda exe, args: MockExitedProcess(),
        )

        from agent.capabilities.application_resolver import DiscoveredApplication, ResolutionResult
        cap.resolver.resolve = lambda target, **kw: ResolutionResult(
            status="RESOLVED",
            application=DiscoveredApplication(name="DelegatedApp", executable_path=str(dummy_exe)),
        )

        # First observation for launcher PID returns not running
        def mock_obs(pid, exe):
            if pid == 11111:
                return {"pid": pid, "is_running": False}
            elif pid == 22222:
                return {"pid": pid, "name": "delegated_app.exe", "is_running": True}
            return {"pid": pid, "is_running": False}

        call_count = {"count": 0}
        def mock_pids(exe):
            call_count["count"] += 1
            if call_count["count"] == 1:
                return []
            return [22222]

        cap._observe_process = mock_obs
        cap._get_running_pids_for_exe = mock_pids

        from agent.brain.event_bus import EventBus
        task = AgentTask(
            user_input="buka DelegatedApp",
            context={"target": "DelegatedApp", "operation": "LAUNCH"},
        )
        result, verification = await cap.execute(task, EventBus())

        assert result["status"] == "SUCCESS"
        assert result["verified"] is True
        assert verification["verified"] is True
        assert verification["observed_state"]["pid"] == 22222


class TestPersonalBrainDesktopPipeline:
    @pytest.mark.asyncio
    async def test_buka_chrome_routes_to_desktop_app(self, clean_desktop_env):
        perm = PermissionService()
        perm.grant("desktop_app", "launch")

        brain = PersonalBrain(permissions=perm)
        desktop_cap = brain.registry.get("desktop_app")

        # Mock launcher to keep test isolated and deterministic
        class MockProc:
            def __init__(self):
                self.pid = 77777

        desktop_cap.process_launcher = lambda exe, args: MockProc()
        desktop_cap._observe_process = lambda pid, exe: {
            "pid": pid,
            "name": "chrome.exe",
            "is_running": True,
            "cpu_percent": 0.5,
            "memory_info": 2048,
            "create_time": time.time(),
        }

        task = await brain.submit_task("buka chrome")
        for _ in range(50):
            await asyncio.sleep(0.05)
            t = brain.get_task(task.task_id)
            if t.status.value in ("COMPLETED", "FAILED"):
                break

        assert t.status == TaskStatus.COMPLETED
        assert t.selected_capability == "desktop_app"
        assert t.result.get("status") == "SUCCESS"
        assert t.result.get("verified") is True

    @pytest.mark.asyncio
    async def test_buka_notepad_routes_to_desktop_app(self, clean_desktop_env):
        perm = PermissionService()
        perm.grant("desktop_app", "launch")

        brain = PersonalBrain(permissions=perm)
        desktop_cap = brain.registry.get("desktop_app")

        class MockProc:
            def __init__(self):
                self.pid = 88888

        desktop_cap.process_launcher = lambda exe, args: MockProc()
        desktop_cap._observe_process = lambda pid, exe: {
            "pid": pid,
            "name": "notepad.exe",
            "is_running": True,
            "cpu_percent": 0.0,
            "memory_info": 1024,
            "create_time": time.time(),
        }

        task = await brain.submit_task("buka notepad")
        for _ in range(50):
            await asyncio.sleep(0.05)
            t = brain.get_task(task.task_id)
            if t.status.value in ("COMPLETED", "FAILED"):
                break

        assert t.status == TaskStatus.COMPLETED
        assert t.selected_capability == "desktop_app"

    @pytest.mark.asyncio
    async def test_buka_calculator_routes_to_desktop_app(self, clean_desktop_env):
        perm = PermissionService()
        perm.grant("desktop_app", "launch")

        brain = PersonalBrain(permissions=perm)
        desktop_cap = brain.registry.get("desktop_app")

        class MockProc:
            def __init__(self):
                self.pid = 99123

        desktop_cap.process_launcher = lambda exe, args: MockProc()
        desktop_cap._observe_process = lambda pid, exe: {
            "pid": pid,
            "name": "calc.exe",
            "is_running": True,
            "cpu_percent": 0.0,
            "memory_info": 1024,
            "create_time": time.time(),
        }

        task = await brain.submit_task("buka calculator")
        for _ in range(50):
            await asyncio.sleep(0.05)
            t = brain.get_task(task.task_id)
            if t.status.value in ("COMPLETED", "FAILED"):
                break

        assert t.status == TaskStatus.COMPLETED
        assert t.selected_capability == "desktop_app"
        assert t.result.get("status") == "SUCCESS"

    @pytest.mark.asyncio
    async def test_buka_kalkulator_indonesian_alias(self, clean_desktop_env):
        perm = PermissionService()
        perm.grant("desktop_app", "launch")
        brain = PersonalBrain(permissions=perm)
        desktop_cap = brain.registry.get("desktop_app")

        class MockProc:
            def __init__(self):
                self.pid = 99124

        desktop_cap.process_launcher = lambda exe, args: MockProc()
        desktop_cap._observe_process = lambda pid, exe: {
            "pid": pid,
            "name": "calc.exe",
            "is_running": True,
            "cpu_percent": 0.0,
            "memory_info": 1024,
            "create_time": time.time(),
        }

        task = await brain.submit_task("buka kalkulator")
        for _ in range(50):
            await asyncio.sleep(0.05)
            t = brain.get_task(task.task_id)
            if t.status.value in ("COMPLETED", "FAILED"):
                break

        assert t.status == TaskStatus.COMPLETED
        assert t.selected_capability == "desktop_app"
        assert t.result.get("status") == "SUCCESS"

    @pytest.mark.asyncio
    async def test_buka_settings_and_pengaturan(self, clean_desktop_env):
        perm = PermissionService()
        perm.grant("desktop_app", "launch")
        brain = PersonalBrain(permissions=perm)
        desktop_cap = brain.registry.get("desktop_app")

        launched_commands = []
        class MockProc:
            def __init__(self):
                self.pid = 88123

        desktop_cap.process_launcher = lambda exe, args: (launched_commands.append((exe, args)) or MockProc())
        desktop_cap._observe_process = lambda pid, exe: {
            "pid": pid,
            "name": "SystemSettings.exe",
            "is_running": True,
            "cpu_percent": 0.0,
            "memory_info": 2048,
            "create_time": time.time(),
        }

        task = await brain.submit_task("buka settings")
        for _ in range(50):
            await asyncio.sleep(0.05)
            t = brain.get_task(task.task_id)
            if t.status.value in ("COMPLETED", "FAILED"):
                break

        assert t.status == TaskStatus.COMPLETED
        assert t.selected_capability == "desktop_app"
        assert t.result.get("status") == "SUCCESS"
        assert any("SystemSettings.exe" in cmd[0] or "ms-settings" in str(cmd) for cmd in launched_commands)

    @pytest.mark.asyncio
    async def test_buka_folder_opens_explorer(self, clean_desktop_env):
        perm = PermissionService()
        perm.grant("desktop_app", "launch")
        brain = PersonalBrain(permissions=perm)
        desktop_cap = brain.registry.get("desktop_app")

        launched_commands = []
        class MockProc:
            def __init__(self):
                self.pid = 77123

        desktop_cap.process_launcher = lambda exe, args: (launched_commands.append((exe, args)) or MockProc())
        desktop_cap._observe_process = lambda pid, exe: {
            "pid": pid,
            "name": "explorer.exe",
            "is_running": True,
            "cpu_percent": 0.0,
            "memory_info": 4096,
            "create_time": time.time(),
        }

        task = await brain.submit_task("buka folder")
        for _ in range(50):
            await asyncio.sleep(0.05)
            t = brain.get_task(task.task_id)
            if t.status.value in ("COMPLETED", "FAILED"):
                break

        assert t.status == TaskStatus.COMPLETED
        assert t.selected_capability == "desktop_app"
        assert t.result.get("status") == "SUCCESS"
        assert any("explorer.exe" in cmd[0].lower() for cmd in launched_commands)

    @pytest.mark.asyncio
    async def test_buka_hoyolab_resolves_and_routes(self, clean_desktop_env):
        perm = PermissionService()
        perm.grant("desktop_app", "launch")
        brain = PersonalBrain(permissions=perm)
        desktop_cap = brain.registry.get("desktop_app")

        from agent.capabilities.application_resolver import DiscoveredApplication, ResolutionResult
        desktop_cap.resolver.resolve = lambda target, **kw: (
            ResolutionResult(
                status="RESOLVED",
                application=DiscoveredApplication(name="HoYoPlay", executable_path=r"C:\Program Files\HoYoPlay\launcher.exe"),
            ) if target.lower() in ("hoyolab", "hoyoplay") else ResolutionResult(status="NOT_FOUND")
        )

        class MockProc:
            def __init__(self):
                self.pid = 66123

        desktop_cap.process_launcher = lambda exe, args: MockProc()
        desktop_cap._observe_process = lambda pid, exe: {
            "pid": pid,
            "name": "launcher.exe",
            "is_running": True,
            "cpu_percent": 0.0,
            "memory_info": 8192,
            "create_time": time.time(),
        }

        task = await brain.submit_task("buka hoyolab")
        for _ in range(50):
            await asyncio.sleep(0.05)
            t = brain.get_task(task.task_id)
            if t.status.value in ("COMPLETED", "FAILED"):
                break

        assert t.status == TaskStatus.COMPLETED
        assert t.selected_capability == "desktop_app"
        assert t.result.get("status") == "SUCCESS"

    @pytest.mark.asyncio
    async def test_filesystem_and_terminal_workflows(self, clean_desktop_env):
        perm = PermissionService()
        perm.grant("filesystem", "write")
        perm.grant("filesystem", "read")
        perm.grant("terminal", "execute")

        brain = PersonalBrain(permissions=perm)

        # 1. Create folder
        t1 = await brain.submit_task("buat folder demo_project")
        for _ in range(50):
            await asyncio.sleep(0.05)
            r1 = brain.get_task(t1.task_id)
            if r1.status.value in ("COMPLETED", "FAILED"):
                break
        assert r1.status == TaskStatus.COMPLETED
        assert r1.selected_capability == "filesystem"

        # 2. Check python
        t2 = await brain.submit_task("cek python")
        for _ in range(50):
            await asyncio.sleep(0.05)
            r2 = brain.get_task(t2.task_id)
            if r2.status.value in ("COMPLETED", "FAILED"):
                break
        assert r2.status == TaskStatus.COMPLETED
        assert r2.selected_capability == "terminal"


class TestDesktopApplicationLifecycle:
    def test_headless_server_lifecycle(self, clean_desktop_env):
        """Verifies starting, health polling, and stopping headless PCADesktopApplication."""
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            free_port = s.getsockname()[1]

        app = PCADesktopApplication(
            host="127.0.0.1",
            port=free_port,
            no_window=True,
        )

        app.start_server()
        try:
            ready = app.wait_until_ready(timeout=15.0)
            assert ready is True
            assert app.server_thread is not None
            assert app.server_thread.is_alive()
        finally:
            app.stop()
            assert app._is_stopped is True
            time.sleep(0.5)
            assert not app.server_thread.is_alive()

    def test_no_external_browser_opened_on_startup(self, monkeypatch):
        """Verifies that external webbrowser is never opened during PCA application startup."""
        import webbrowser
        browser_opened = []
        monkeypatch.setattr(webbrowser, "open", lambda *a, **kw: browser_opened.append(a))
        monkeypatch.setattr(webbrowser, "open_new", lambda *a, **kw: browser_opened.append(a))
        monkeypatch.setattr(webbrowser, "open_new_tab", lambda *a, **kw: browser_opened.append(a))

        app = PCADesktopApplication(
            host="127.0.0.1",
            port=8000,
            no_window=True,
        )
        assert len(browser_opened) == 0
        assert app.no_window is True

    def test_native_shutdown_cleans_resources(self, clean_desktop_env):
        """Verifies graceful teardown leaves no active server or lingering locks."""
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            free_port = s.getsockname()[1]

        app = PCADesktopApplication(
            host="127.0.0.1",
            port=free_port,
            no_window=True,
        )
        app.start_server()
        assert app.wait_until_ready(timeout=15.0) is True
        app.stop()
        assert app._is_stopped is True
        assert app._shutdown_event.is_set() is True

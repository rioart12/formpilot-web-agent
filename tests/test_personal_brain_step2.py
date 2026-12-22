"""
Step 2 tests: PersonalBrain, EventBus, CapabilityRegistry, and BrowserCapability boundary.

Tests verify:
1. PersonalBrain can create a task.
2. PersonalBrain produces a minimal plan.
3. BrowserCapability delegates — its interface matches what PersonalBrain calls.
4. EventBus emits and replays structured lifecycle events.
5. Unsupported capabilities return NOT_IMPLEMENTED and raise NotImplementedError.
6. PersonalBrain routes an unknown task to browser (conservative default).

These tests do NOT spin up a live browser or call Bedrock.
Stub capabilities replace real ones so the suite runs offline and fast.

NOTE on asyncio: PersonalBrain.submit_task() uses asyncio.create_task() internally.
To avoid inter-test event-loop bleed in pytest-asyncio, all TestPersonalBrain tests
use _run_task() which calls _run_loop() directly and awaits it, giving deterministic
sequential execution without background tasks leaking across test boundaries.
"""

import asyncio
import pytest
from typing import Any, Dict, Tuple

from agent.brain.models import (
    AgentTask,
    BrainEvent,
    BrainEventType,
    CapabilityStatus,
    TaskStatus,
    TaskStage,
)
from agent.brain.event_bus import EventBus
from agent.brain.personal_brain import PersonalBrain
from agent.capabilities.base import BaseCapability
from agent.capabilities.browser_capability import BrowserCapability
from agent.capabilities.filesystem_capability import FilesystemCapability
from agent.capabilities.terminal_capability import TerminalCapability
from agent.capabilities.registry import CapabilityRegistry


# ---------------------------------------------------------------------------
# Stub capabilities used only in tests
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _clean_env_for_step2(monkeypatch):
    monkeypatch.delenv("PCA_FILESYSTEM_ROOT", raising=False)
    monkeypatch.delenv("PCA_TERMINAL_ROOT", raising=False)
    monkeypatch.delenv("PCA_DOWNLOAD_DIR", raising=False)

class _SuccessCapability(BaseCapability):
    """Stub capability that always reports verified success."""

    @property
    def name(self) -> str:
        return "stub_success"

    @property
    def description(self) -> str:
        return "Always succeeds"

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
        result = {"success": True, "stub": True}
        verification = {"verified": True, "method": "stub", "evidence": {}}
        return result, verification


class _FailCapability(BaseCapability):
    """Stub capability that executes but fails verification."""

    @property
    def name(self) -> str:
        return "stub_fail"

    @property
    def description(self) -> str:
        return "Always fails verification"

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
        result = {"success": False}
        verification = {"verified": False, "method": "stub", "evidence": {}}
        return result, verification


# ---------------------------------------------------------------------------
# Test helper: run the brain loop directly (no asyncio.create_task)
# ---------------------------------------------------------------------------

async def _run_task(
    brain: PersonalBrain,
    user_input: str,
    context: dict = None,
) -> AgentTask:
    """
    Create an AgentTask and run the brain loop synchronously (awaited directly).

    This avoids asyncio.create_task() so background tasks do not bleed
    across test event loops in pytest-asyncio. The EventBus, task state,
    and event history are updated exactly as they would be in production.
    """
    task = AgentTask(user_input=user_input)
    brain._tasks[task.task_id] = task

    await brain.event_bus.emit(BrainEvent(
        task_id=task.task_id,
        type=BrainEventType.TASK_CREATED,
        data={"user_input": user_input},
    ))

    await brain._run_loop(task, context or {})
    return task


# ---------------------------------------------------------------------------
# EventBus tests
# ---------------------------------------------------------------------------

class TestEventBus:
    @pytest.mark.asyncio
    async def test_emit_and_receive(self):
        bus = EventBus()
        received = []

        async def handler(event: BrainEvent):
            received.append(event)

        task_id = "TASK_test_001"
        bus.subscribe(task_id, handler)

        evt = BrainEvent(task_id=task_id, type=BrainEventType.TASK_CREATED, data={})
        await bus.emit(evt)

        assert len(received) == 1
        assert received[0].type == BrainEventType.TASK_CREATED

    @pytest.mark.asyncio
    async def test_history_replay(self):
        bus = EventBus()
        task_id = "TASK_test_002"

        for event_type in [BrainEventType.TASK_CREATED, BrainEventType.PLAN_CREATED]:
            await bus.emit(BrainEvent(task_id=task_id, type=event_type, data={}))

        history = bus.get_history(task_id)
        assert len(history) == 2
        assert history[0].type == BrainEventType.TASK_CREATED
        assert history[1].type == BrainEventType.PLAN_CREATED

    @pytest.mark.asyncio
    async def test_subscriber_exception_does_not_stop_others(self):
        bus = EventBus()
        task_id = "TASK_test_003"
        received_by_second = []

        async def bad_handler(event: BrainEvent):
            raise RuntimeError("subscriber exploded")

        async def good_handler(event: BrainEvent):
            received_by_second.append(event)

        bus.subscribe(task_id, bad_handler)
        bus.subscribe(task_id, good_handler)

        evt = BrainEvent(task_id=task_id, type=BrainEventType.TASK_CREATED, data={})
        await bus.emit(evt)

        assert len(received_by_second) == 1

    @pytest.mark.asyncio
    async def test_unsubscribe(self):
        bus = EventBus()
        task_id = "TASK_test_004"
        received = []

        async def handler(event: BrainEvent):
            received.append(event)

        bus.subscribe(task_id, handler)
        bus.unsubscribe(task_id, handler)

        await bus.emit(BrainEvent(task_id=task_id, type=BrainEventType.TASK_CREATED, data={}))
        assert len(received) == 0

    def test_event_to_dict_structure(self):
        evt = BrainEvent(
            task_id="TASK_x",
            type=BrainEventType.CAPABILITY_SELECTED,
            data={"capability": "browser"},
        )
        d = evt.to_dict()
        assert d["task_id"] == "TASK_x"
        assert d["type"] == "CAPABILITY_SELECTED"
        assert d["data"]["capability"] == "browser"
        assert "event_id" in d
        assert "timestamp" in d


# ---------------------------------------------------------------------------
# CapabilityRegistry tests
# ---------------------------------------------------------------------------

class TestCapabilityRegistry:
    def test_all_three_registered(self):
        reg = CapabilityRegistry()
        names = {cap.name for cap in reg.list_all()}
        assert "browser" in names
        assert "filesystem" in names
        assert "terminal" in names

    def test_browser_is_available(self):
        reg = CapabilityRegistry()
        browser = reg.get("browser")
        assert browser is not None
        assert browser.status == CapabilityStatus.AVAILABLE

    def test_filesystem_is_not_implemented(self):
        reg = CapabilityRegistry()
        fs = reg.get("filesystem")
        assert fs is not None
        assert fs.status == CapabilityStatus.NOT_IMPLEMENTED

    def test_terminal_is_not_implemented(self):
        reg = CapabilityRegistry()
        term = reg.get("terminal")
        assert term is not None
        assert term.status == CapabilityStatus.NOT_IMPLEMENTED

    def test_select_returns_browser_for_url_input(self):
        reg = CapabilityRegistry()
        cap = reg.select("Go to https://example.com and fill the form")
        assert cap is not None
        assert cap.name == "browser"

    def test_select_defaults_to_browser_for_unknown_input(self):
        reg = CapabilityRegistry()
        cap = reg.select("Do something unclear with no URL or file")
        assert cap is not None
        assert cap.name == "browser"

    def test_select_not_implemented_for_file_input(self):
        reg = CapabilityRegistry()
        stub = reg.select_not_implemented("simpan file ini ke folder Research")
        assert stub is not None
        assert stub.name == "filesystem"


# ---------------------------------------------------------------------------
# Not-implemented capability tests
# ---------------------------------------------------------------------------

class TestNotImplementedCapabilities:
    @pytest.mark.asyncio
    async def test_filesystem_execute_raises(self):
        fs = FilesystemCapability()
        task = AgentTask(user_input="simpan file")
        bus = EventBus()
        with pytest.raises(NotImplementedError):
            await fs.execute(task, bus)

    @pytest.mark.asyncio
    async def test_terminal_execute_raises(self):
        term = TerminalCapability()
        task = AgentTask(user_input="run git status")
        bus = EventBus()
        with pytest.raises(NotImplementedError):
            await term.execute(task, bus)

    def test_filesystem_status(self):
        assert FilesystemCapability().status == CapabilityStatus.NOT_IMPLEMENTED

    def test_terminal_status(self):
        assert TerminalCapability().status == CapabilityStatus.NOT_IMPLEMENTED


# ---------------------------------------------------------------------------
# PersonalBrain core tests (stub capabilities, no live browser)
# ---------------------------------------------------------------------------

class TestPersonalBrain:
    def _brain_with_stub(self, stub_cap: BaseCapability) -> PersonalBrain:
        """
        Build a PersonalBrain whose registry contains ONLY the stub capability.

        This prevents real browser/filesystem/terminal capabilities from running
        during tests. The stub is the sole dispatcher.
        """
        brain = PersonalBrain()
        brain.registry._capabilities = {stub_cap.name: stub_cap}
        return brain

    @pytest.mark.asyncio
    async def test_task_created(self):
        # Verify initial state immediately after submit, before the loop runs.
        brain = self._brain_with_stub(_SuccessCapability())
        task = await brain.submit_task("test task", {})
        assert task.task_id.startswith("TASK_")
        assert task.status == TaskStatus.CREATED

    @pytest.mark.asyncio
    async def test_task_reaches_completed(self):
        brain = self._brain_with_stub(_SuccessCapability())
        task = await _run_task(brain, "test task")
        assert task.status == TaskStatus.COMPLETED

    @pytest.mark.asyncio
    async def test_task_plan_created(self):
        brain = self._brain_with_stub(_SuccessCapability())
        task = await _run_task(brain, "test task")
        assert isinstance(task.plan, list)
        assert len(task.plan) > 0

    @pytest.mark.asyncio
    async def test_task_capability_selected(self):
        brain = self._brain_with_stub(_SuccessCapability())
        task = await _run_task(brain, "https://example.com fill form")
        assert task.selected_capability is not None

    @pytest.mark.asyncio
    async def test_task_failed_when_verification_fails(self):
        brain = self._brain_with_stub(_FailCapability())
        task = await _run_task(brain, "do something")
        assert task.status == TaskStatus.FAILED
        assert task.verification is not None
        assert task.verification["verified"] is False

    @pytest.mark.asyncio
    async def test_events_emitted_in_order(self):
        brain = self._brain_with_stub(_SuccessCapability())
        task = await _run_task(brain, "test task")

        history = brain.event_bus.get_history(task.task_id)
        types = [e.type for e in history]

        # TASK_CREATED is emitted by _run_task before _run_loop.
        assert types[0] == BrainEventType.TASK_CREATED
        # TASK_COMPLETED must be present when the stub succeeds.
        assert BrainEventType.TASK_COMPLETED in types

    @pytest.mark.asyncio
    async def test_not_implemented_capability_blocks_task(self):
        """
        When only a NOT_IMPLEMENTED capability matches, the task must be BLOCKED
        with an informative message. Must NOT silently fail or pretend to execute.
        """
        brain = PersonalBrain()
        brain.registry._capabilities = {"filesystem": FilesystemCapability()}
        task = await _run_task(brain, "simpan file ke folder Research")
        assert task.status == TaskStatus.BLOCKED
        assert task.error is not None
        assert "not implemented" in task.error.lower()

    @pytest.mark.asyncio
    async def test_verification_data_stored_on_task(self):
        brain = self._brain_with_stub(_SuccessCapability())
        task = await _run_task(brain, "test task")
        assert task.verification is not None
        assert task.verification.get("verified") is True

    @pytest.mark.asyncio
    async def test_get_task_returns_none_for_unknown_id(self):
        brain = PersonalBrain()
        assert brain.get_task("TASK_doesnotexist") is None

    @pytest.mark.asyncio
    async def test_list_capabilities_returns_all_three(self):
        brain = PersonalBrain()
        caps = brain.list_capabilities()
        names = {c.name for c in caps}
        assert {"browser", "filesystem", "terminal"}.issubset(names)


# ---------------------------------------------------------------------------
# BrowserCapability interface tests (no live browser)
# ---------------------------------------------------------------------------

class TestBrowserCapabilityInterface:
    def test_name(self):
        assert BrowserCapability().name == "browser"

    def test_status_available(self):
        assert BrowserCapability().status == CapabilityStatus.AVAILABLE

    def test_matches_url(self):
        cap = BrowserCapability()
        assert cap.matches("go to https://example.com")

    def test_matches_daftar(self):
        cap = BrowserCapability()
        assert cap.matches("daftarin gue ke event ini")

    def test_matches_form(self):
        cap = BrowserCapability()
        assert cap.matches("fill the registration form")

    def test_description_not_empty(self):
        cap = BrowserCapability()
        assert len(cap.description) > 10

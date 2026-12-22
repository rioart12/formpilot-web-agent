"""
tests/test_end_to_end_step10.py

Step 10: End-to-End Personal Agent Orchestration tests.

18 test scenarios covering:
 1. ArtifactBus deposit and retrieve
 2. extract_artifacts_from_result + inject_artifacts_into_params
 3. OperationalTrace basic entry lifecycle
 4. OperationalTrace replanned entry replacement
 5. Single-capability task completes — new events emitted
 6. Cross-capability task: FS → Terminal artifact handoff
 7. task.artifacts populated after subgoal completion
 8. ACTION_STARTED / ACTION_COMPLETED emitted per subgoal
 9. ORCHESTRATION_TRACE event emitted at task end
10. Verification failure → FAILED status
11. Capability UNAVAILABLE → BLOCKED status
12. Ambiguity triggers AWAITING_USER
13. Destructive operation triggers confirmation request
14. Confirmation denied → FAILED
15. Partial failure: first SG succeeds, second fails — trace reflects both
16. Relevant experience triggers EXPERIENCE_APPLIED event
17. Irrelevant experience is not applied to unrelated task
18. Operational trace contains only factual fields (no chain-of-thought)

All tests are deterministic, local, no live network.
Capabilities are replaced with controlled test doubles.
Brain loops run directly (not via asyncio.create_task) for determinism.
"""

import asyncio
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pytest

from agent.brain.models import (
    AgentTask,
    BrainEvent,
    BrainEventType,
    CapabilityStatus,
    SubGoal,
    SubGoalStatus,
    TaskStatus,
)
from agent.brain.event_bus import EventBus
from agent.brain.personal_brain import PersonalBrain
from agent.capabilities.base import BaseCapability
from agent.experience.models import (
    ExperienceRecord,
    ExperienceScope,
    ExperienceStatus,
)
from agent.experience.service import ExperienceService
from agent.experience.store import ExperienceStore
from agent.orchestrator.artifact_bus import (
    ArtifactBus,
    extract_artifacts_from_result,
    inject_artifacts_into_params,
)
from agent.orchestrator.operational_trace import OperationalTrace, TraceStatus
from agent.user_model.service import UserModelService
from agent.user_model.store import UserModelStore


# ---------------------------------------------------------------------------
# Capability test doubles using abstract property pattern
# ---------------------------------------------------------------------------

class _SuccessCap(BaseCapability):
    """Capability that always returns verified success."""

    def __init__(self, cap_name: str = "mock_cap", result_extra: Optional[Dict[str, Any]] = None):
        self._name = cap_name
        self._result_extra = result_extra or {}

    @property
    def name(self) -> str:
        return self._name

    @property
    def description(self) -> str:
        return f"Mock success capability ({self._name})"

    @property
    def status(self) -> CapabilityStatus:
        return CapabilityStatus.AVAILABLE

    def matches(self, user_input: str) -> bool:
        return True

    async def execute(self, task: AgentTask, event_bus: EventBus) -> Tuple[Dict, Dict]:
        result = {"success": True, "status": "OK", "output": f"{self._name} done", **self._result_extra}
        verification = {"verified": True, "method": "mock", "evidence": {}}
        return result, verification


class _FailCap(BaseCapability):
    """Capability that always returns unverified failure."""

    def __init__(self, cap_name: str = "mock_fail"):
        self._name = cap_name

    @property
    def name(self) -> str:
        return self._name

    @property
    def description(self) -> str:
        return f"Mock fail capability ({self._name})"

    @property
    def status(self) -> CapabilityStatus:
        return CapabilityStatus.AVAILABLE

    def matches(self, user_input: str) -> bool:
        return True

    async def execute(self, task: AgentTask, event_bus: EventBus) -> Tuple[Dict, Dict]:
        result = {"success": False, "status": "ERROR", "error": "simulated failure"}
        verification = {"verified": False, "method": "mock", "evidence": {}}
        return result, verification


class _UnavailableCap(BaseCapability):
    """Capability that is UNAVAILABLE."""

    def __init__(self, cap_name: str = "mock_unavail"):
        self._name = cap_name

    @property
    def name(self) -> str:
        return self._name

    @property
    def description(self) -> str:
        return f"Mock unavailable ({self._name})"

    @property
    def status(self) -> CapabilityStatus:
        return CapabilityStatus.UNAVAILABLE

    def matches(self, user_input: str) -> bool:
        return True

    async def execute(self, task: AgentTask, event_bus: EventBus) -> Tuple[Dict, Dict]:
        raise NotImplementedError("Unavailable")


class _FsProducesCap(BaseCapability):
    """Simulates filesystem search producing a path artifact."""

    @property
    def name(self) -> str:
        return "filesystem"

    @property
    def description(self) -> str:
        return "Mock filesystem capability"

    @property
    def status(self) -> CapabilityStatus:
        return CapabilityStatus.AVAILABLE

    def matches(self, user_input: str) -> bool:
        return True

    async def execute(self, task: AgentTask, event_bus: EventBus) -> Tuple[Dict, Dict]:
        result = {
            "success": True,
            "status": "OK",
            "path": "/tmp/found_file.txt",
            "found_files": ["/tmp/found_file.txt"],
        }
        verification = {"verified": True, "method": "mock"}
        return result, verification


class _TerminalConsumesCap(BaseCapability):
    """Simulates terminal execution that can receive an injected path."""

    def __init__(self):
        self.received_path: Optional[str] = None

    @property
    def name(self) -> str:
        return "terminal"

    @property
    def description(self) -> str:
        return "Mock terminal capability"

    @property
    def status(self) -> CapabilityStatus:
        return CapabilityStatus.AVAILABLE

    def matches(self, user_input: str) -> bool:
        return True

    async def execute(self, task: AgentTask, event_bus: EventBus) -> Tuple[Dict, Dict]:
        self.received_path = task.context.get("path")
        result = {
            "success": True,
            "status": "OK",
            "output": f"ran with path={self.received_path}",
        }
        verification = {"verified": True, "method": "mock"}
        return result, verification


# ---------------------------------------------------------------------------
# Test helpers
# ---------------------------------------------------------------------------

def _make_stores():
    """Return isolated (tempfile-backed) service instances."""
    td = tempfile.mkdtemp()
    um_store = UserModelStore(storage_path=Path(td) / "um.json")
    exp_store = ExperienceStore(storage_path=Path(td) / "exp.json")
    return um_store, exp_store


def _make_brain(*caps: BaseCapability) -> PersonalBrain:
    um_store, exp_store = _make_stores()
    brain = PersonalBrain(
        user_model=UserModelService(store=um_store),
        experience_service=ExperienceService(store=exp_store),
    )
    for cap in caps:
        brain.registry.register(cap)
    return brain


def _get_events(brain: PersonalBrain, task_id: str) -> List[BrainEvent]:
    """Return all events emitted for a given task (from event_bus history log)."""
    return brain.event_bus.get_history(task_id)


async def _run_direct(brain: PersonalBrain, user_input: str, context: Optional[Dict] = None) -> AgentTask:
    """Run the brain loop directly (awaited, not as background task) for deterministic tests."""
    task = AgentTask(user_input=user_input, context=dict(context or {}))
    brain._tasks[task.task_id] = task
    await brain._run_loop(task, task.context)
    return task


# ---------------------------------------------------------------------------
# 1-2: ArtifactBus unit tests
# ---------------------------------------------------------------------------

def test_artifact_bus_deposit_retrieve_has():
    """ArtifactBus stores and retrieves artifacts; has() works correctly."""
    bus = ArtifactBus()
    bus.deposit("0.path", "/tmp/file.txt")
    bus.deposit("last.found_files", ["/tmp/a.py", "/tmp/b.py"])

    assert bus.retrieve("0.path") == "/tmp/file.txt"
    assert bus.retrieve("last.found_files") == ["/tmp/a.py", "/tmp/b.py"]
    assert bus.retrieve("missing", "fallback") == "fallback"
    assert bus.has("0.path") is True
    assert bus.has("nonexistent") is False
    assert len(bus) == 2


def test_artifact_bus_extract_and_inject_roundtrip():
    """extract_artifacts_from_result and inject_artifacts_into_params work together."""
    bus = ArtifactBus()

    # SG 0 produces a path and found_files
    result_sg0 = {
        "success": True,
        "path": "/tmp/report.txt",
        "found_files": ["/tmp/report.txt"],
    }
    extract_artifacts_from_result(result_sg0, 0, bus)

    assert bus.retrieve("0.path") == "/tmp/report.txt"
    assert bus.retrieve("last.path") == "/tmp/report.txt"

    # SG 1 has no path — should receive injected path
    params_sg1 = {"command": ["cat"]}
    enriched = inject_artifacts_into_params(params_sg1, bus, 1)
    assert enriched["path"] == "/tmp/report.txt"
    assert enriched["command"] == ["cat"]  # existing key preserved

    # SG 1 already has a path — should NOT overwrite it
    params_with_path = {"path": "/other/file.txt"}
    enriched2 = inject_artifacts_into_params(params_with_path, bus, 1)
    assert enriched2["path"] == "/other/file.txt"


# ---------------------------------------------------------------------------
# 3-4: OperationalTrace unit tests
# ---------------------------------------------------------------------------

def test_operational_trace_basic_lifecycle():
    """OperationalTrace creates, completes, and serializes entries correctly."""
    trace = OperationalTrace(task_id="T1", user_input="find and run")

    e1 = trace.begin_subgoal(0, "SG_A", "find files", "filesystem", "search")
    e1.complete(True, "found 3 files")

    e2 = trace.begin_subgoal(1, "SG_B", "run tests", "terminal", "execute_command")
    e2.complete(False, "exit code 1")

    trace.finalize(TraceStatus.FAILED, "run failed")
    d = trace.to_dict()

    assert d["task_id"] == "T1"
    assert d["final_status"] == "FAILED"
    assert d["subgoal_count"] == 2
    assert d["entries"][0]["status"] == "COMPLETED"
    assert d["entries"][0]["outcome_summary"] == "found 3 files"
    assert d["entries"][1]["status"] == "FAILED"
    assert d["final_summary"] == "run failed"


def test_operational_trace_replanned_entry_replaces_original():
    """When a subgoal is replanned, begin_subgoal with same ID replaces the entry, not appends."""
    trace = OperationalTrace(task_id="T2", user_input="do something")

    e1 = trace.begin_subgoal(0, "SG_X", "initial try", "browser", "browse")
    e1.replanned = True
    e1.complete(False, "failed")

    # Same subgoal_id — should replace
    e2 = trace.begin_subgoal(0, "SG_X", "initial try", "filesystem", "read")
    e2.complete(True, "read succeeded")

    trace.finalize(TraceStatus.COMPLETED)
    d = trace.to_dict()

    assert d["subgoal_count"] == 1
    assert d["entries"][0]["status"] == "COMPLETED"
    assert d["final_status"] == "COMPLETED"


# ---------------------------------------------------------------------------
# 5: Single-capability task — new Step 10 events emitted
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_e2e_single_capability_action_events():
    """Simple task: ACTION_STARTED, ACTION_COMPLETED, ORCHESTRATION_TRACE all emitted."""
    cap = _SuccessCap("filesystem")
    brain = _make_brain(cap)

    context = {
        "subgoals": [
            SubGoal(description="find file", capability="filesystem", action="search", params={"query": "report.txt"}),
        ]
    }
    task = await _run_direct(brain, "find report.txt", context=context)

    assert task.status == TaskStatus.COMPLETED

    events = _get_events(brain, task.task_id)
    event_types = [e.type for e in events]
    assert BrainEventType.ACTION_STARTED in event_types
    assert BrainEventType.ACTION_COMPLETED in event_types
    assert BrainEventType.ORCHESTRATION_TRACE in event_types

    # Operational trace attached to task
    assert task.operational_trace is not None
    assert task.operational_trace["final_status"] == "COMPLETED"


# ---------------------------------------------------------------------------
# 6: Cross-capability artifact handoff FS → Terminal
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_e2e_artifact_handoff_fs_to_terminal():
    """FS subgoal produces path artifact; Terminal subgoal receives it via injection."""
    fs_cap = _FsProducesCap()
    term_cap = _TerminalConsumesCap()
    brain = _make_brain(fs_cap, term_cap)

    context = {
        "subgoals": [
            SubGoal(
                description="search for test files",
                capability="filesystem",
                action="search",
                params={"query": "test_*.py"},
            ),
            SubGoal(
                description="run pytest on found files",
                capability="terminal",
                action="execute_command",
                params={"command": ["pytest"]},  # no path yet
            ),
        ]
    }
    task = await _run_direct(brain, "find and run tests", context=context)

    assert task.status == TaskStatus.COMPLETED
    # path artifact from SG0 should be in task.artifacts
    assert "last.path" in task.artifacts
    assert task.artifacts["last.path"] == "/tmp/found_file.txt"
    # Terminal capability received the injected path
    assert term_cap.received_path == "/tmp/found_file.txt"
    # Trace has 2 entries, both COMPLETED
    assert task.operational_trace["subgoal_count"] == 2
    assert all(e["status"] == "COMPLETED" for e in task.operational_trace["entries"])


# ---------------------------------------------------------------------------
# 7: task.artifacts populated
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_e2e_task_artifacts_populated():
    """task.artifacts dict is populated with artifacts from completed subgoals."""
    cap = _SuccessCap("filesystem", result_extra={"path": "/data/output.csv"})
    brain = _make_brain(cap)

    context = {
        "subgoals": [
            SubGoal(description="read file", capability="filesystem", action="read", params={"path": "/data/output.csv"}),
        ]
    }
    task = await _run_direct(brain, "read output.csv", context=context)

    assert task.status == TaskStatus.COMPLETED
    assert "last.path" in task.artifacts
    assert task.artifacts["last.path"] == "/data/output.csv"


# ---------------------------------------------------------------------------
# 8: ACTION_STARTED / ACTION_COMPLETED emitted for each subgoal
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_e2e_action_events_per_subgoal():
    """ACTION_STARTED and ACTION_COMPLETED are emitted once per subgoal."""
    cap = _SuccessCap("browser")
    brain = _make_brain(cap)

    context = {
        "subgoals": [
            SubGoal(description="navigate", capability="browser", action="navigate", params={"url": "http://ex.com"}),
            SubGoal(description="search", capability="browser", action="search", params={"query": "python"}),
        ]
    }
    task = await _run_direct(brain, "go to ex.com and search python", context=context)

    assert task.status == TaskStatus.COMPLETED
    events = _get_events(brain, task.task_id)
    started = [e for e in events if e.type == BrainEventType.ACTION_STARTED]
    completed = [e for e in events if e.type == BrainEventType.ACTION_COMPLETED]
    assert len(started) == 2
    assert len(completed) == 2


# ---------------------------------------------------------------------------
# 9: ORCHESTRATION_TRACE event emitted at task end
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_e2e_orchestration_trace_event():
    """ORCHESTRATION_TRACE event is emitted once at the end of task execution."""
    cap = _SuccessCap("terminal")
    brain = _make_brain(cap)

    context = {
        "subgoals": [
            SubGoal(description="echo", capability="terminal", action="execute_command", params={"command": ["echo", "hi"]}),
        ]
    }
    task = await _run_direct(brain, "echo hi", context=context)

    events = _get_events(brain, task.task_id)
    trace_events = [e for e in events if e.type == BrainEventType.ORCHESTRATION_TRACE]
    assert len(trace_events) == 1
    trace_data = trace_events[0].data
    assert trace_data["task_id"] == task.task_id
    assert "entries" in trace_data
    assert trace_data["final_status"] == "COMPLETED"


# ---------------------------------------------------------------------------
# 10: Verification failure → FAILED
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_e2e_verification_failure_marks_failed():
    """When capability returns verified=False and no retry succeeds, task is FAILED."""
    cap = _FailCap("filesystem")
    brain = _make_brain(cap)

    context = {
        "subgoals": [
            SubGoal(description="search missing", capability="filesystem", action="search", params={"query": "missing.txt"}),
        ]
    }
    task = await _run_direct(brain, "find missing file", context=context)

    assert task.status == TaskStatus.FAILED
    assert task.operational_trace is not None
    assert task.operational_trace["final_status"] == "FAILED"


# ---------------------------------------------------------------------------
# 11: Capability UNAVAILABLE → BLOCKED
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_e2e_capability_unavailable_blocks_task():
    """If the selected capability is UNAVAILABLE, task is BLOCKED; trace reflects BLOCKED."""
    cap = _UnavailableCap("filesystem")
    brain = _make_brain(cap)

    context = {
        "subgoals": [
            SubGoal(description="list files", capability="filesystem", action="list", params={}),
        ]
    }
    task = await _run_direct(brain, "list files", context=context)

    assert task.status == TaskStatus.BLOCKED
    assert task.operational_trace is not None
    assert task.operational_trace["final_status"] == "BLOCKED"


# ---------------------------------------------------------------------------
# 12: Ambiguity triggers AWAITING_USER
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_e2e_ambiguity_triggers_awaiting_user():
    """Ambiguous input triggers AWAITING_USER before execution."""
    cap = _SuccessCap("desktop_app")
    brain = _make_brain(cap)

    # Inject ambiguity into context to force ASK decision
    context = {"ambiguity_detected": True, "ambiguity_options": ["notepad", "calc"]}
    task = await _run_direct(brain, "open it", context=context)

    assert task.status == TaskStatus.AWAITING_USER
    assert task.clarification_request is not None


# ---------------------------------------------------------------------------
# 13: Destructive operation requires confirmation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_e2e_destructive_requires_confirmation():
    """A DELETE intent causes a confirmation request before execution."""
    cap = _SuccessCap("filesystem")
    brain = _make_brain(cap)

    task = await _run_direct(brain, "delete all files in /tmp/reports")

    assert task.status == TaskStatus.AWAITING_USER
    assert task.confirmation_request is not None


# ---------------------------------------------------------------------------
# 14: Confirmation denied cancels task
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_e2e_confirmation_denied_fails_task():
    """When user denies confirmation, PersonalBrain.confirm_task(confirmed=False) marks task FAILED."""
    cap = _SuccessCap("filesystem")
    brain = _make_brain(cap)

    # Step 1: Submit destructive task — expect AWAITING_USER with confirmation_request
    task = await _run_direct(brain, "delete all reports in /tmp")

    # Step 2: User denies confirmation via confirm_task API
    updated_task = await brain.confirm_task(task.task_id, confirmed=False, await_completion=False)

    assert updated_task.status == TaskStatus.FAILED
    assert updated_task.error is not None


# ---------------------------------------------------------------------------
# 15: Partial failure — mixed trace entries
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_e2e_partial_failure_trace_entries():
    """Two subgoals: first succeeds, second fails — trace shows COMPLETED then FAILED."""
    success_cap = _SuccessCap("filesystem")
    fail_cap = _FailCap("terminal")
    brain = _make_brain(success_cap, fail_cap)

    context = {
        "subgoals": [
            SubGoal(description="read config", capability="filesystem", action="read", params={"path": "config.txt"}),
            SubGoal(description="run build", capability="terminal", action="execute_command", params={"command": ["make"]}),
        ]
    }
    task = await _run_direct(brain, "read config and run build", context=context)

    assert task.status == TaskStatus.FAILED
    entries = task.operational_trace["entries"]
    assert entries[0]["status"] == "COMPLETED"
    assert entries[1]["status"] == "FAILED"


# ---------------------------------------------------------------------------
# 16: Relevant experience triggers EXPERIENCE_APPLIED event
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_e2e_relevant_experience_applied():
    """A confirmed experience with matching task signature causes EXPERIENCE_APPLIED event."""
    td = tempfile.mkdtemp()
    exp_store = ExperienceStore(storage_path=Path(td) / "exp.json")
    um_store = UserModelStore(storage_path=Path(td) / "um.json")

    # Pre-load a confirmed experience with matching signature
    exp = ExperienceRecord(
        task_signature="find_test_files_run",
        task_description="find test files and run them",
        context={},
        actions=["search", "pytest"],
        outcome={"status": "COMPLETED"},
        lessons=["Use pytest -x for fail-fast"],
        scope=ExperienceScope.TASK,
        confidence=0.9,
        status=ExperienceStatus.CONFIRMED,
        source="user_correction",
        evidence=["corrected_once"],
    )
    exp_store.save(exp)

    cap = _SuccessCap("terminal")
    brain = PersonalBrain(
        experience_service=ExperienceService(store=exp_store),
        user_model=UserModelService(store=um_store),
    )
    brain.registry.register(cap)

    context = {
        "subgoals": [
            SubGoal(description="run tests", capability="terminal", action="execute_command", params={"command": ["pytest"]}),
        ]
    }
    task = await _run_direct(brain, "find test files and run them", context=context)

    events = _get_events(brain, task.task_id)
    exp_events = [e for e in events if e.type == BrainEventType.EXPERIENCE_APPLIED]
    assert len(exp_events) >= 1


# ---------------------------------------------------------------------------
# 17: Irrelevant experience not applied
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_e2e_irrelevant_experience_not_applied():
    """Experience for web scraping is NOT applied to a local file operation."""
    td = tempfile.mkdtemp()
    exp_store = ExperienceStore(storage_path=Path(td) / "exp.json")
    um_store = UserModelStore(storage_path=Path(td) / "um.json")

    exp = ExperienceRecord(
        task_signature="scrape_web_product_prices",
        task_description="scrape product prices from website",
        context={},
        actions=["navigate", "extract"],
        outcome={"status": "COMPLETED"},
        lessons=["Use pagination headers to find next page"],
        scope=ExperienceScope.ENVIRONMENT,
        scope_id="shop.example.com",
        confidence=0.8,
        status=ExperienceStatus.CONFIRMED,
        source="user_correction",
        evidence=["corrected_once"],
    )
    exp_store.save(exp)

    cap = _SuccessCap("filesystem")
    brain = PersonalBrain(
        experience_service=ExperienceService(store=exp_store),
        user_model=UserModelService(store=um_store),
    )
    brain.registry.register(cap)

    context = {
        "subgoals": [
            SubGoal(description="move local file", capability="filesystem", action="move",
                    params={"path": "old.txt", "destination": "archive/"}),
        ]
    }
    task = await _run_direct(brain, "move old.txt to archive folder", context=context)

    events = _get_events(brain, task.task_id)
    exp_events = [e for e in events if e.type == BrainEventType.EXPERIENCE_APPLIED]
    assert len(exp_events) == 0


# ---------------------------------------------------------------------------
# 18: Operational trace contains only factual fields (no chain-of-thought)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_e2e_trace_no_chain_of_thought():
    """Operational trace entries contain only factual operation fields, not reasoning."""
    cap = _SuccessCap("browser")
    brain = _make_brain(cap)

    context = {
        "subgoals": [
            SubGoal(description="navigate to site", capability="browser", action="navigate",
                    params={"url": "http://example.com"}),
        ]
    }
    task = await _run_direct(brain, "go to example.com", context=context)

    assert task.operational_trace is not None
    for entry in task.operational_trace.get("entries", []):
        # No internal reasoning fields
        assert "reasoning" not in entry
        assert "chain_of_thought" not in entry
        assert "llm_response" not in entry
        assert "internal_state" not in entry
        # Required factual fields present
        assert "description" in entry
        assert "status" in entry
        assert "capability" in entry
        assert "index" in entry

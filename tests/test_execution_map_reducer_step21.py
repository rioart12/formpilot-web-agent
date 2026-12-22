"""
Tests for Step 21 Execution Map Event Reducer & Lifecycle.

Validates:
1. Normalization of all 15 BrainEvent types into UI lifecycle states.
2. Resilience against duplicate / out-of-order event delivery.
3. Subgoal ordering and connector state progression.
4. Error capture, retry tracking, recovery replanning, and verification evidence.
5. Clarification, confirmation, and voice state transitions.
"""

import pytest
from typing import Any, Dict, List, Optional


class ExecutionMapStateReducer:
    """Python reference mirror of agent/runtime/static/demo.html event reducer."""

    def __init__(self):
        self.task_id: Optional[str] = None
        self.task_status: Optional[str] = None
        self.steps: List[Dict[str, Any]] = []
        self.selected_id: Optional[str] = None
        self.voice_state: str = "idle"
        self.voice_text: str = ""
        self.reflected: bool = False
        self.recent_tasks: List[Dict[str, Any]] = []

    def to_node_status(self, raw: str) -> str:
        MAP = {
            "PENDING": "WAITING", "CREATED": "WAITING", "WAITING": "WAITING",
            "PLANNED": "PLANNED",
            "RUNNING": "RUNNING", "IN_PROGRESS": "RUNNING", "EXECUTING": "RUNNING",
            "UNDERSTANDING": "RUNNING", "PLANNING": "RUNNING", "OBSERVING": "OBSERVING",
            "VERIFYING": "VERIFYING",
            "RETRYING": "RETRYING",
            "RECOVERING": "RECOVERING",
            "COMPLETED": "COMPLETED", "VERIFIED": "COMPLETED",
            "FAILED": "FAILED",
            "BLOCKED": "BLOCKED", "AWAITING_USER": "BLOCKED",
            "SKIPPED": "SKIPPED",
            "CANCELLED": "CANCELLED", "STOPPED": "CANCELLED",
        }
        return MAP.get(raw, "WAITING")

    def conn_cls(self, status: str) -> str:
        if status in ("COMPLETED", "VERIFIED"):
            return "ok"
        if status in ("FAILED", "CANCELLED"):
            return "fail"
        if status in ("RUNNING", "OBSERVING", "VERIFYING", "RETRYING", "RECOVERING"):
            return "run"
        return ""

    def upsert(self, partial: Dict[str, Any]) -> None:
        step_id = partial.get("id")
        idx = next((i for i, s in enumerate(self.steps) if s["id"] == step_id), -1)
        if idx == -1:
            self.steps.append({
                "id": step_id,
                "parent_id": partial.get("parent_id"),
                "order": partial.get("order", 99),
                "capability": partial.get("capability", "unknown"),
                "title": partial.get("title", "Step"),
                "description": partial.get("description", ""),
                "status": partial.get("status", "WAITING"),
                "duration_ms": partial.get("duration_ms"),
                "verification": partial.get("verification"),
                "clarify": partial.get("clarify"),
                "confirm": partial.get("confirm"),
                "error": partial.get("error"),
            })
        else:
            e = self.steps[idx]
            # Guard against out-of-order events regressing completed steps
            if e["status"] in ("COMPLETED", "VERIFIED") and partial.get("status") in (
                "WAITING", "PLANNED", "RUNNING", "OBSERVING"
            ):
                partial = {k: v for k, v in partial.items() if k != "status"}
            for k, v in partial.items():
                if v is not None:
                    e[k] = v
        self.steps.sort(key=lambda s: s.get("order", 99))

    def on_brain_event(self, e: Dict[str, Any]) -> None:
        t = e.get("type")
        d = e.get("data") or {}
        event_task_id = e.get("task_id")

        if event_task_id and self.task_id and event_task_id != self.task_id and t != "TASK_CREATED":
            return

        if t == "TASK_CREATED":
            self.task_id = event_task_id
            self.task_status = "RUNNING"
            self.steps = []
            self.selected_id = None
            self.reflected = False
            self.upsert({
                "id": "sys-understand",
                "parent_id": None,
                "order": 0,
                "capability": "understand",
                "title": "Understand",
                "description": "Parsing intent",
                "status": "RUNNING",
            })

        elif t == "TASK_UNDERSTOOD":
            self.upsert({
                "id": "sys-understand",
                "status": "COMPLETED",
                "description": "Intent parsed",
            })
            self.upsert({
                "id": "sys-plan",
                "parent_id": None,
                "order": 1,
                "capability": "plan",
                "title": "Plan",
                "description": "Generating steps",
                "status": "RUNNING",
            })

        elif t == "PLAN_CREATED":
            subgoals = d.get("subgoals") or []
            self.upsert({
                "id": "sys-plan",
                "status": "COMPLETED",
                "description": f"{len(subgoals)} steps",
            })
            for i, sg in enumerate(subgoals):
                self.upsert({
                    "id": sg.get("id") or f"sg-{i}",
                    "parent_id": None,
                    "order": 10 + i,
                    "capability": sg.get("capability") or "unknown",
                    "title": sg.get("action", "step").replace("_", " ").title(),
                    "description": sg.get("description", ""),
                    "status": "PLANNED",
                })

        elif t == "SUBGOAL_STARTED":
            if d.get("subgoal_id"):
                self.upsert({"id": d["subgoal_id"], "status": "RUNNING"})

        elif t == "ACTION_STARTED":
            if d.get("subgoal_id"):
                self.upsert({
                    "id": d["subgoal_id"],
                    "status": "RUNNING",
                    "capability": d.get("capability"),
                    "title": d.get("action", "action").replace("_", " ").title() if d.get("action") else None,
                })

        elif t == "ACTION_COMPLETED":
            if d.get("subgoal_id"):
                self.upsert({
                    "id": d["subgoal_id"],
                    "status": "OBSERVING",
                    "duration_ms": d.get("duration_ms"),
                })

        elif t == "VERIFICATION_STARTED":
            if d.get("subgoal_id"):
                self.upsert({"id": d["subgoal_id"], "status": "VERIFYING"})

        elif t == "VERIFICATION_COMPLETED":
            if d.get("subgoal_id"):
                vst = "COMPLETED" if (d.get("verified") or d.get("status") == "VERIFIED") else "FAILED"
                self.upsert({
                    "id": d["subgoal_id"],
                    "status": vst,
                    "verification": {
                        "status": vst,
                        "message": d.get("message", ""),
                        "evidence": d.get("evidence", []),
                        "verified": bool(d.get("verified")),
                    },
                })

        elif t == "SUBGOAL_COMPLETED":
            if d.get("subgoal_id"):
                self.upsert({
                    "id": d["subgoal_id"],
                    "status": "COMPLETED",
                    "duration_ms": d.get("duration_ms"),
                    "verification": d.get("verification"),
                })

        elif t == "ACTION_RETRY":
            if d.get("subgoal_id"):
                self.upsert({
                    "id": d["subgoal_id"],
                    "status": "RETRYING",
                    "error": f"Retry #{d.get('attempt', 1)}: {d.get('reason') or d.get('error') or 'Retrying'}",
                })

        elif t == "ACTION_REPLAN":
            if d.get("subgoal_id"):
                self.upsert({
                    "id": d["subgoal_id"],
                    "status": "RECOVERING",
                    "error": f"Replanning: {d.get('reason') or d.get('error') or 'Replanning'}",
                })

        elif t == "EXPERIENCE_CANDIDATE_CREATED":
            self.reflected = True

        elif t == "TASK_COMPLETED":
            self.task_status = "COMPLETED"
            for s in self.steps:
                if s["status"] in ("RUNNING", "OBSERVING", "VERIFYING", "PLANNED", "RETRYING", "RECOVERING"):
                    s["status"] = "COMPLETED"
            self.reflected = True
            self.recent_tasks.append({"id": self.task_id, "status": "COMPLETED"})

        elif t == "TASK_FAILED":
            self.task_status = "FAILED"
            has_failed = False
            for s in self.steps:
                if s["status"] in ("RUNNING", "OBSERVING", "VERIFYING", "RETRYING", "RECOVERING"):
                    s["status"] = "FAILED"
                    s["error"] = d.get("reason", "Task failed")
                    has_failed = True
            if not has_failed and self.steps:
                last = next((s for s in self.steps if s["status"] != "COMPLETED"), self.steps[-1])
                if last:
                    last["status"] = "FAILED"
                    last["error"] = d.get("reason", "Task failed")
            for s in self.steps:
                if s["status"] in ("WAITING", "PLANNED"):
                    s["status"] = "SKIPPED"
            self.recent_tasks.append({"id": self.task_id, "status": "FAILED"})

        elif t in ("TASK_BLOCKED", "USER_CLARIFICATION_REQUIRED", "USER_CONFIRMATION_REQUIRED"):
            self.task_status = "AWAITING_USER"
            target_id = d.get("subgoal_id")
            if not target_id:
                running = next((s for s in self.steps if s["status"] in ("RUNNING", "OBSERVING", "WAITING", "PLANNED")), None)
                if running:
                    target_id = running["id"]
            if target_id:
                self.upsert({
                    "id": target_id,
                    "status": "BLOCKED",
                    "clarify": d if t == "USER_CLARIFICATION_REQUIRED" else None,
                    "confirm": d if t == "USER_CONFIRMATION_REQUIRED" else None,
                })

        elif t == "VOICE_STATE_CHANGED":
            self.voice_state = d.get("state", "idle")

        elif t == "VOICE_TRANSCRIBED":
            self.voice_text = d.get("text", "")
            self.voice_state = "idle"


# ==============================================================================
# 15 Test Cases for Execution Map Event Reducer
# ==============================================================================

def test_01_task_created():
    reducer = ExecutionMapStateReducer()
    reducer.on_brain_event({
        "type": "TASK_CREATED",
        "task_id": "task-001",
        "data": {},
    })
    assert reducer.task_id == "task-001"
    assert reducer.task_status == "RUNNING"
    assert len(reducer.steps) == 1
    assert reducer.steps[0]["id"] == "sys-understand"
    assert reducer.steps[0]["status"] == "RUNNING"
    assert reducer.reflected is False


def test_02_task_understood():
    reducer = ExecutionMapStateReducer()
    reducer.on_brain_event({"type": "TASK_CREATED", "task_id": "task-001"})
    reducer.on_brain_event({"type": "TASK_UNDERSTOOD", "task_id": "task-001"})
    assert reducer.steps[0]["id"] == "sys-understand"
    assert reducer.steps[0]["status"] == "COMPLETED"
    assert reducer.steps[1]["id"] == "sys-plan"
    assert reducer.steps[1]["status"] == "RUNNING"


def test_03_plan_created_with_subgoals():
    reducer = ExecutionMapStateReducer()
    reducer.on_brain_event({"type": "TASK_CREATED", "task_id": "task-001"})
    reducer.on_brain_event({"type": "TASK_UNDERSTOOD", "task_id": "task-001"})
    reducer.on_brain_event({
        "type": "PLAN_CREATED",
        "task_id": "task-001",
        "data": {
            "subgoals": [
                {"id": "sg-1", "action": "open_app", "capability": "desktop_app", "description": "Open Calc"},
                {"id": "sg-2", "action": "open_explorer", "capability": "desktop_app", "description": "Open Downloads"},
            ]
        }
    })
    assert reducer.steps[1]["id"] == "sys-plan"
    assert reducer.steps[1]["status"] == "COMPLETED"
    assert reducer.steps[1]["description"] == "2 steps"
    assert len(reducer.steps) == 4  # sys-understand, sys-plan, sg-1, sg-2
    assert reducer.steps[2]["id"] == "sg-1"
    assert reducer.steps[2]["status"] == "PLANNED"
    assert reducer.steps[3]["id"] == "sg-2"
    assert reducer.steps[3]["status"] == "PLANNED"


def test_04_subgoal_started():
    reducer = ExecutionMapStateReducer()
    reducer.on_brain_event({"type": "TASK_CREATED", "task_id": "t1"})
    reducer.on_brain_event({
        "type": "PLAN_CREATED",
        "task_id": "t1",
        "data": {"subgoals": [{"id": "sg-1", "action": "run_command", "capability": "terminal"}]}
    })
    reducer.on_brain_event({"type": "SUBGOAL_STARTED", "task_id": "t1", "data": {"subgoal_id": "sg-1"}})
    sg = next(s for s in reducer.steps if s["id"] == "sg-1")
    assert sg["status"] == "RUNNING"


def test_05_action_started():
    reducer = ExecutionMapStateReducer()
    reducer.on_brain_event({"type": "TASK_CREATED", "task_id": "t1"})
    reducer.on_brain_event({
        "type": "ACTION_STARTED",
        "task_id": "t1",
        "data": {"subgoal_id": "sg-1", "action": "launch_process", "capability": "terminal"}
    })
    sg = next(s for s in reducer.steps if s["id"] == "sg-1")
    assert sg["status"] == "RUNNING"
    assert sg["title"] == "Launch Process"
    assert sg["capability"] == "terminal"


def test_06_action_completed_observing():
    reducer = ExecutionMapStateReducer()
    reducer.on_brain_event({"type": "TASK_CREATED", "task_id": "t1"})
    reducer.on_brain_event({"type": "ACTION_STARTED", "task_id": "t1", "data": {"subgoal_id": "sg-1"}})
    reducer.on_brain_event({
        "type": "ACTION_COMPLETED",
        "task_id": "t1",
        "data": {"subgoal_id": "sg-1", "duration_ms": 320}
    })
    sg = next(s for s in reducer.steps if s["id"] == "sg-1")
    assert sg["status"] == "OBSERVING"
    assert sg["duration_ms"] == 320


def test_07_verification_started():
    reducer = ExecutionMapStateReducer()
    reducer.on_brain_event({"type": "TASK_CREATED", "task_id": "t1"})
    reducer.on_brain_event({"type": "VERIFICATION_STARTED", "task_id": "t1", "data": {"subgoal_id": "sg-1"}})
    sg = next(s for s in reducer.steps if s["id"] == "sg-1")
    assert sg["status"] == "VERIFYING"


def test_08_verification_completed_pass_and_fail():
    reducer = ExecutionMapStateReducer()
    reducer.on_brain_event({"type": "TASK_CREATED", "task_id": "t1"})
    # Case A: pass
    reducer.on_brain_event({
        "type": "VERIFICATION_COMPLETED",
        "task_id": "t1",
        "data": {"subgoal_id": "sg-1", "verified": True, "message": "File exists", "evidence": ["path: foo.txt"]}
    })
    sg1 = next(s for s in reducer.steps if s["id"] == "sg-1")
    assert sg1["status"] == "COMPLETED"
    assert sg1["verification"]["verified"] is True
    assert "path: foo.txt" in sg1["verification"]["evidence"]

    # Case B: fail
    reducer.on_brain_event({
        "type": "VERIFICATION_COMPLETED",
        "task_id": "t1",
        "data": {"subgoal_id": "sg-2", "verified": False, "message": "File missing"}
    })
    sg2 = next(s for s in reducer.steps if s["id"] == "sg-2")
    assert sg2["status"] == "FAILED"
    assert sg2["verification"]["verified"] is False


def test_09_subgoal_completed():
    reducer = ExecutionMapStateReducer()
    reducer.on_brain_event({"type": "TASK_CREATED", "task_id": "t1"})
    reducer.on_brain_event({
        "type": "SUBGOAL_COMPLETED",
        "task_id": "t1",
        "data": {"subgoal_id": "sg-1", "duration_ms": 450, "verification": {"verified": True}}
    })
    sg = next(s for s in reducer.steps if s["id"] == "sg-1")
    assert sg["status"] == "COMPLETED"
    assert sg["duration_ms"] == 450


def test_10_action_retry():
    reducer = ExecutionMapStateReducer()
    reducer.on_brain_event({"type": "TASK_CREATED", "task_id": "t1"})
    reducer.on_brain_event({
        "type": "ACTION_RETRY",
        "task_id": "t1",
        "data": {"subgoal_id": "sg-1", "attempt": 2, "reason": "Network timeout, retrying..."}
    })
    sg = next(s for s in reducer.steps if s["id"] == "sg-1")
    assert sg["status"] == "RETRYING"
    assert "Retry #2: Network timeout" in sg["error"]
    assert reducer.to_node_status(sg["status"]) == "RETRYING"


def test_11_action_replan():
    reducer = ExecutionMapStateReducer()
    reducer.on_brain_event({"type": "TASK_CREATED", "task_id": "t1"})
    reducer.on_brain_event({
        "type": "ACTION_REPLAN",
        "task_id": "t1",
        "data": {"subgoal_id": "sg-1", "reason": "Target directory missing, synthesizing create_dir"}
    })
    sg = next(s for s in reducer.steps if s["id"] == "sg-1")
    assert sg["status"] == "RECOVERING"
    assert "Target directory missing" in sg["error"]
    assert reducer.to_node_status(sg["status"]) == "RECOVERING"


def test_12_task_completed_and_experience_reflection():
    reducer = ExecutionMapStateReducer()
    reducer.on_brain_event({"type": "TASK_CREATED", "task_id": "t1"})
    reducer.on_brain_event({
        "type": "PLAN_CREATED",
        "task_id": "t1",
        "data": {"subgoals": [{"id": "sg-1", "status": "RUNNING"}]}
    })
    reducer.on_brain_event({"type": "EXPERIENCE_CANDIDATE_CREATED", "task_id": "t1", "data": {}})
    assert reducer.reflected is True

    reducer.on_brain_event({"type": "TASK_COMPLETED", "task_id": "t1", "data": {}})
    assert reducer.task_status == "COMPLETED"
    assert reducer.steps[0]["status"] == "COMPLETED"
    assert reducer.reflected is True
    assert len(reducer.recent_tasks) == 1
    assert reducer.recent_tasks[0]["status"] == "COMPLETED"


def test_13_task_failed():
    reducer = ExecutionMapStateReducer()
    reducer.on_brain_event({"type": "TASK_CREATED", "task_id": "t1"})
    reducer.on_brain_event({"type": "TASK_UNDERSTOOD", "task_id": "t1"})
    reducer.on_brain_event({
        "type": "PLAN_CREATED",
        "task_id": "t1",
        "data": {"subgoals": [{"id": "sg-1", "action": "run"}]}
    })
    reducer.on_brain_event({
        "type": "SUBGOAL_STARTED",
        "task_id": "t1",
        "data": {"subgoal_id": "sg-1"}
    })
    reducer.on_brain_event({
        "type": "TASK_FAILED",
        "task_id": "t1",
        "data": {"reason": "Process exited with code 1"}
    })
    assert reducer.task_status == "FAILED"
    sg = next(s for s in reducer.steps if s["id"] == "sg-1")
    assert sg["status"] == "FAILED"
    assert sg["error"] == "Process exited with code 1"
    assert len(reducer.recent_tasks) == 1
    assert reducer.recent_tasks[0]["status"] == "FAILED"


def test_14_task_blocked_clarify_and_confirm():
    reducer = ExecutionMapStateReducer()
    reducer.on_brain_event({"type": "TASK_CREATED", "task_id": "t1"})
    reducer.on_brain_event({
        "type": "PLAN_CREATED",
        "task_id": "t1",
        "data": {"subgoals": [{"id": "sg-1", "status": "RUNNING"}]}
    })
    # Clarify
    reducer.on_brain_event({
        "type": "USER_CLARIFICATION_REQUIRED",
        "task_id": "t1",
        "data": {"subgoal_id": "sg-1", "question": "Which file do you want to delete?", "options": ["a.txt", "b.txt"]}
    })
    assert reducer.task_status == "AWAITING_USER"
    sg = next(s for s in reducer.steps if s["id"] == "sg-1")
    assert sg["status"] == "BLOCKED"
    assert sg["clarify"]["options"] == ["a.txt", "b.txt"]

    # Confirm
    reducer.on_brain_event({
        "type": "USER_CONFIRMATION_REQUIRED",
        "task_id": "t1",
        "data": {"subgoal_id": "sg-1", "message": "Confirm deletion of a.txt"}
    })
    assert sg["confirm"]["message"] == "Confirm deletion of a.txt"


def test_15_voice_states_and_out_of_order_resilience():
    reducer = ExecutionMapStateReducer()
    reducer.on_brain_event({"type": "VOICE_STATE_CHANGED", "data": {"state": "listening"}})
    assert reducer.voice_state == "listening"

    reducer.on_brain_event({"type": "VOICE_TRANSCRIBED", "data": {"text": "Buka Calculator"}})
    assert reducer.voice_state == "idle"
    assert reducer.voice_text == "Buka Calculator"

    # Out of order resilience test:
    reducer.on_brain_event({"type": "TASK_CREATED", "task_id": "t2"})
    reducer.upsert({"id": "sg-x", "status": "COMPLETED", "title": "Done Step"})
    assert reducer.steps[-1]["status"] == "COMPLETED"

    # Stale ACTION_STARTED or WAITING arriving late MUST NOT regress status:
    reducer.upsert({"id": "sg-x", "status": "RUNNING"})
    assert reducer.steps[-1]["status"] == "COMPLETED"

    reducer.upsert({"id": "sg-x", "status": "PLANNED"})
    assert reducer.steps[-1]["status"] == "COMPLETED"

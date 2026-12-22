"""
Data models for long-horizon task planning and execution.
"""

from enum import Enum
import time
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class PlanStepState(str, Enum):
    """Lifecycle state of an individual step in an execution plan."""
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"
    BLOCKED = "BLOCKED"


class PlanCondition(BaseModel):
    """Explicit condition attached to a plan step for prerequisite checks."""
    check: str = "exists"  # "exists", "not_exists", "is_running", "not_running"
    target_type: str = "directory"  # "directory", "file", "application", "process"
    target: str = ""
    negated: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "check": self.check,
            "target_type": self.target_type,
            "target": self.target,
            "negated": self.negated,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PlanCondition":
        return cls(
            check=data.get("check", "exists"),
            target_type=data.get("target_type", data.get("type", "directory")),
            target=data.get("target", ""),
            negated=data.get("negated", False),
        )


class PlanStep(BaseModel):
    """A structured step within a multi-action execution plan."""
    id: int
    description: str
    intent: str
    capability: str
    action: str = ""
    target: Optional[str] = None
    parameters: Dict[str, Any] = Field(default_factory=dict)
    depends_on: List[int] = Field(default_factory=list)
    condition: Optional[PlanCondition] = None
    verification_required: bool = True
    state: PlanStepState = PlanStepState.PENDING
    retry_count: int = 0
    result: Optional[Dict[str, Any]] = None
    verification: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "description": self.description,
            "intent": self.intent,
            "capability": self.capability,
            "action": self.action,
            "target": self.target,
            "parameters": self.parameters,
            "depends_on": self.depends_on,
            "condition": self.condition.to_dict() if self.condition else None,
            "verification_required": self.verification_required,
            "state": self.state.value,
            "retry_count": self.retry_count,
            "result": self.result,
            "verification": self.verification,
            "error": self.error,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PlanStep":
        cond_data = data.get("condition")
        condition = PlanCondition.from_dict(cond_data) if cond_data else None
        state_val = data.get("state", PlanStepState.PENDING.value)
        return cls(
            id=data.get("id", 1),
            description=data.get("description", ""),
            intent=data.get("intent", ""),
            capability=data.get("capability", ""),
            action=data.get("action", ""),
            target=data.get("target"),
            parameters=data.get("parameters", {}),
            depends_on=data.get("depends_on", []),
            condition=condition,
            verification_required=data.get("verification_required", True),
            state=PlanStepState(state_val) if isinstance(state_val, str) else state_val,
            retry_count=data.get("retry_count", 0),
            result=data.get("result"),
            verification=data.get("verification"),
            error=data.get("error"),
        )


class ExecutionPlan(BaseModel):
    """
    Structured execution plan representing a decomposed long-horizon task.
    """
    goal: str
    steps: List[PlanStep] = Field(default_factory=list)
    created_at: float = Field(default_factory=time.time)
    updated_at: float = Field(default_factory=time.time)

    def get_step(self, step_id: int) -> Optional[PlanStep]:
        for step in self.steps:
            if step.id == step_id:
                return step
        return None

    def get_runnable_steps(self) -> List[PlanStep]:
        """Returns steps whose dependencies are satisfied and are still pending."""
        completed_ids = {s.id for s in self.steps if s.state in (PlanStepState.COMPLETED, PlanStepState.SKIPPED)}
        runnable = []
        for step in self.steps:
            if step.state == PlanStepState.PENDING:
                if all(dep in completed_ids for dep in step.depends_on):
                    runnable.append(step)
        return runnable

    def mark_step_completed(
        self,
        step_id: int,
        result: Optional[Dict[str, Any]] = None,
        verification: Optional[Dict[str, Any]] = None,
    ) -> None:
        step = self.get_step(step_id)
        if step:
            step.state = PlanStepState.COMPLETED
            step.result = result
            step.verification = verification
            self.updated_at = time.time()

    def mark_step_failed(self, step_id: int, error: str) -> None:
        step = self.get_step(step_id)
        if step:
            step.state = PlanStepState.FAILED
            step.error = error
            self.updated_at = time.time()

    def mark_step_skipped(self, step_id: int, reason: str = "") -> None:
        step = self.get_step(step_id)
        if step:
            step.state = PlanStepState.SKIPPED
            step.error = reason
            self.updated_at = time.time()

    def is_completed(self) -> bool:
        if not self.steps:
            return False
        return all(s.state in (PlanStepState.COMPLETED, PlanStepState.SKIPPED) for s in self.steps)

    def is_failed(self) -> bool:
        return any(s.state == PlanStepState.FAILED for s in self.steps)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "goal": self.goal,
            "steps": [s.to_dict() for s in self.steps],
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ExecutionPlan":
        steps = [PlanStep.from_dict(s) for s in data.get("steps", [])]
        return cls(
            goal=data.get("goal", ""),
            steps=steps,
            created_at=data.get("created_at", time.time()),
            updated_at=data.get("updated_at", time.time()),
        )

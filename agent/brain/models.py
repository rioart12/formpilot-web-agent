"""
Core data models for the Personal Cognitive Agent.

These are the minimal representations needed for Step 2.
Later steps will extend them (User Model, Memory, Experience, etc.).
"""

import time
import uuid
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Task lifecycle
# ---------------------------------------------------------------------------

class TaskStatus(str, Enum):
    CREATED = "CREATED"
    UNDERSTANDING = "UNDERSTANDING"
    PLANNING = "PLANNING"
    SELECTING_CAPABILITY = "SELECTING_CAPABILITY"
    EXECUTING = "EXECUTING"
    VERIFYING = "VERIFYING"
    AWAITING_USER = "AWAITING_USER"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"
    PLANNED = "PLANNED"
    RUNNING = "RUNNING"
    WAITING = "WAITING"


class TaskStage(str, Enum):
    UNDERSTAND = "UNDERSTAND"
    PLAN = "PLAN"
    SELECT_CAPABILITY = "SELECT_CAPABILITY"
    EXECUTE = "EXECUTE"
    VERIFY = "VERIFY"
    REFLECT = "REFLECT"


class SubGoalStatus(str, Enum):
    """Lifecycle status of an individual plan subgoal."""
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    BLOCKED = "BLOCKED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


class SubGoal(BaseModel):
    """A minimal structured subgoal in an adaptive plan."""
    id: str = Field(default_factory=lambda: f"SG_{uuid.uuid4().hex[:6]}")
    description: str
    capability: Optional[str] = None
    action: Optional[str] = None
    params: Dict[str, Any] = Field(default_factory=dict)
    status: SubGoalStatus = SubGoalStatus.PENDING
    result: Optional[Dict[str, Any]] = None
    verification: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    condition: Optional[Dict[str, Any]] = None
    depends_on: List[Any] = Field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "description": self.description,
            "capability": self.capability,
            "action": self.action,
            "params": self.params,
            "status": self.status.value,
            "result": self.result,
            "verification": self.verification,
            "error": self.error,
            "condition": self.condition,
            "depends_on": self.depends_on,
        }


class VerificationStatus(str, Enum):
    """Explicit status of an external state observation check."""
    VERIFIED = "VERIFIED"
    FAILED = "FAILED"
    MISMATCH = "MISMATCH"
    NOT_CHECKED = "NOT_CHECKED"
    UNAVAILABLE = "UNAVAILABLE"


class VerificationResult(BaseModel):
    """Structured result of observing external state post-action."""
    status: VerificationStatus = VerificationStatus.NOT_CHECKED
    expected_state: Optional[Dict[str, Any]] = None
    observed_state: Optional[Dict[str, Any]] = None
    evidence: Dict[str, Any] = Field(default_factory=dict)
    mismatch: Optional[str] = None
    verified: bool = False
    verified_at: float = Field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status.value,
            "expected_state": self.expected_state,
            "observed_state": self.observed_state,
            "evidence": self.evidence,
            "mismatch": self.mismatch,
            "verified": self.verified,
            "verified_at": self.verified_at,
        }


class AgentTask(BaseModel):
    """
    A single unit of work submitted by the user to PersonalBrain.
    """
    task_id: str = Field(default_factory=lambda: f"TASK_{uuid.uuid4().hex[:10]}")
    user_input: str
    status: TaskStatus = TaskStatus.CREATED
    current_stage: TaskStage = TaskStage.UNDERSTAND

    # Set by the brain during planning
    selected_capability: Optional[str] = None
    plan: List[str] = Field(default_factory=list)
    subgoals: List[SubGoal] = Field(default_factory=list)

    # Set during execution  -  points to the underlying capability session
    capability_session_id: Optional[str] = None

    context: Dict[str, Any] = Field(default_factory=dict)
    user_feedback: Optional[Dict[str, Any]] = None
    clarification_request: Optional[Dict[str, Any]] = None
    confirmation_request: Optional[Dict[str, Any]] = None

    # Retry and replan counters
    retry_count: int = 0
    replan_count: int = 0
    action_count: int = 0

    # Populated after execution + verification
    result: Optional[Dict[str, Any]] = None
    verification: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

    canonical_task: Optional[Dict[str, Any]] = None

    # Step 10: cross-subgoal artifact store and user-facing trace
    artifacts: Dict[str, Any] = Field(default_factory=dict)
    operational_trace: Optional[Dict[str, Any]] = None

    created_at: float = Field(default_factory=time.time)
    updated_at: float = Field(default_factory=time.time)

    def touch(self) -> None:
        self.updated_at = time.time()


# ---------------------------------------------------------------------------
# Capability registry models
# ---------------------------------------------------------------------------

class CapabilityStatus(str, Enum):
    AVAILABLE = "AVAILABLE"
    NOT_IMPLEMENTED = "NOT_IMPLEMENTED"
    UNAVAILABLE = "UNAVAILABLE"


class CapabilityInfo(BaseModel):
    """Describes a registered capability and its current availability."""
    name: str
    description: str
    status: CapabilityStatus
    handled_keywords: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Brain event types (EventBus)
# ---------------------------------------------------------------------------

class BrainEventType(str, Enum):
    TASK_CREATED = "TASK_CREATED"
    TASK_UNDERSTOOD = "TASK_UNDERSTOOD"
    PLAN_CREATED = "PLAN_CREATED"
    CAPABILITY_SELECTED = "CAPABILITY_SELECTED"
    CAPABILITY_NOT_AVAILABLE = "CAPABILITY_NOT_AVAILABLE"
    EXECUTION_STARTED = "EXECUTION_STARTED"
    EXECUTION_COMPLETED = "EXECUTION_COMPLETED"
    VERIFICATION_STARTED = "VERIFICATION_STARTED"
    VERIFICATION_COMPLETED = "VERIFICATION_COMPLETED"
    EXPERIENCE_APPLIED = "EXPERIENCE_APPLIED"
    EXPERIENCE_CANDIDATE_CREATED = "EXPERIENCE_CANDIDATE_CREATED"
    TASK_COMPLETED = "TASK_COMPLETED"
    TASK_FAILED = "TASK_FAILED"

    # Step 7: Adaptive controller events
    ACTION_RETRY = "ACTION_RETRY"
    ACTION_REPLAN = "ACTION_REPLAN"
    USER_CLARIFICATION_REQUIRED = "USER_CLARIFICATION_REQUIRED"
    USER_CONFIRMATION_REQUIRED = "USER_CONFIRMATION_REQUIRED"
    VERIFICATION_REQUIRED = "VERIFICATION_REQUIRED"
    TASK_BLOCKED = "TASK_BLOCKED"
    SUBGOAL_STARTED = "SUBGOAL_STARTED"
    SUBGOAL_COMPLETED = "SUBGOAL_COMPLETED"
    ADAPTIVE_DECISION_MADE = "ADAPTIVE_DECISION_MADE"

    # Step 9: Language understanding events
    LANGUAGE_UNDERSTOOD = "LANGUAGE_UNDERSTOOD"
    USER_VOCABULARY_LEARNED = "USER_VOCABULARY_LEARNED"

    # Step 10: End-to-end orchestration events
    ACTION_STARTED = "ACTION_STARTED"
    ACTION_COMPLETED = "ACTION_COMPLETED"
    ORCHESTRATION_TRACE = "ORCHESTRATION_TRACE"

    # Step 18: Voice interaction events
    VOICE_STATE_CHANGED = "VOICE_STATE_CHANGED"
    VOICE_TRANSCRIBED = "VOICE_TRANSCRIBED"
    VOICE_SPEAKING_STARTED = "VOICE_SPEAKING_STARTED"
    VOICE_SPEAKING_STOPPED = "VOICE_SPEAKING_STOPPED"


class BrainEvent(BaseModel):
    """
    A structured lifecycle event emitted by PersonalBrain.

    Does NOT expose internal chain-of-thought.
    Contains only operational facts: what happened, which capability, outcome.
    """
    event_id: str = Field(default_factory=lambda: f"BEVT_{uuid.uuid4().hex[:8]}")
    task_id: str
    type: BrainEventType
    timestamp: float = Field(default_factory=time.time)
    data: Dict[str, Any] = Field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "event_id": self.event_id,
            "task_id": self.task_id,
            "type": self.type.value,
            "timestamp": self.timestamp,
            "data": self.data,
        }

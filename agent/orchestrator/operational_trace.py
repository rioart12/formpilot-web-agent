"""
OperationalTrace  -  user-facing execution summary for Step 10.

Records what the agent DID (capability, action, outcome) per subgoal.
Does NOT expose internal chain-of-thought, planning reasoning, or raw
LLM outputs. The trace is a factual log of agent actions for the user.

Final states reported in the trace:
    COMPLETED    -  all subgoals succeeded and verification passed
    FAILED       -  one or more subgoals failed with no recovery
    BLOCKED      -  a required capability was unavailable
    AWAITING_USER  -  agent needs user input to continue
    PARTIAL      -  some subgoals succeeded, task ended before completion
    CANCELLED    -  user declined confirmation for a destructive operation
"""

import time
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class TraceStatus(str, Enum):
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"
    AWAITING_USER = "AWAITING_USER"
    PARTIAL = "PARTIAL"
    CANCELLED = "CANCELLED"
    IN_PROGRESS = "IN_PROGRESS"


class TraceEntry(BaseModel):
    """One step in the operational trace."""
    index: int
    subgoal_id: str
    description: str
    capability: Optional[str] = None
    action: Optional[str] = None
    status: str = "PENDING"
    outcome_summary: Optional[str] = None
    artifacts_produced: List[str] = Field(default_factory=list)
    artifacts_consumed: List[str] = Field(default_factory=list)
    retries: int = 0
    replanned: bool = False
    started_at: float = Field(default_factory=time.time)
    ended_at: Optional[float] = None

    def complete(self, success: bool, summary: Optional[str] = None) -> None:
        self.status = "COMPLETED" if success else "FAILED"
        self.outcome_summary = summary
        self.ended_at = time.time()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "index": self.index,
            "subgoal_id": self.subgoal_id,
            "description": self.description,
            "capability": self.capability,
            "action": self.action,
            "status": self.status,
            "outcome_summary": self.outcome_summary,
            "artifacts_produced": self.artifacts_produced,
            "artifacts_consumed": self.artifacts_consumed,
            "retries": self.retries,
            "replanned": self.replanned,
            "duration_s": round((self.ended_at - self.started_at), 3) if self.ended_at else None,
        }


class OperationalTrace(BaseModel):
    """
    User-facing trace of agent execution.

    Built incrementally as subgoals execute.
    Attached to AgentTask.context["operational_trace"] at task end.
    """
    task_id: str
    user_input: str
    entries: List[TraceEntry] = Field(default_factory=list)
    final_status: TraceStatus = TraceStatus.IN_PROGRESS
    final_summary: Optional[str] = None
    started_at: float = Field(default_factory=time.time)
    ended_at: Optional[float] = None

    def begin_subgoal(
        self,
        index: int,
        subgoal_id: str,
        description: str,
        capability: Optional[str] = None,
        action: Optional[str] = None,
    ) -> TraceEntry:
        entry = TraceEntry(
            index=index,
            subgoal_id=subgoal_id,
            description=description,
            capability=capability,
            action=action,
        )
        # replace if same subgoal_id already exists (replanned)
        self.entries = [e for e in self.entries if e.subgoal_id != subgoal_id]
        self.entries.append(entry)
        return entry

    def get_entry(self, subgoal_id: str) -> Optional[TraceEntry]:
        for e in self.entries:
            if e.subgoal_id == subgoal_id:
                return e
        return None

    def finalize(
        self,
        status: TraceStatus,
        summary: Optional[str] = None,
    ) -> None:
        self.final_status = status
        self.final_summary = summary
        self.ended_at = time.time()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_id": self.task_id,
            "user_input": self.user_input,
            "final_status": self.final_status.value,
            "final_summary": self.final_summary,
            "subgoal_count": len(self.entries),
            "entries": [e.to_dict() for e in self.entries],
            "duration_s": round((self.ended_at - self.started_at), 3) if self.ended_at else None,
        }

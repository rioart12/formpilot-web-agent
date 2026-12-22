"""
Data models for the Experience Engine in Personal Cognitive Agent (PCA).

Represents structured experiences learned from task interactions, reflection,
and user feedback. Enforces scope boundaries and security sanitization.
"""

import re
import time
import uuid
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ExperienceStatus(str, Enum):
    """
    Lifecycle status of an experience record.

    CANDIDATE  - Proposed lesson derived from interaction/reflection.
    VALIDATED  - Observed to hold true across multiple interactions or explicitly verified.
    CONFIRMED  - Explicitly acknowledged by the user as a confirmed recurring experience.
    STALE      - Outdated or no longer observed to succeed.
    SUPERSEDED - Replaced by a newer conflicting experience record.
    """
    CANDIDATE = "CANDIDATE"
    VALIDATED = "VALIDATED"
    CONFIRMED = "CONFIRMED"
    STALE = "STALE"
    SUPERSEDED = "SUPERSEDED"


class ExperienceScope(str, Enum):
    """
    Operational scope of the experience.

    USER        - User-level general pattern across tasks.
    PROJECT     - Bound to a specific project.
    TASK        - Bound to a specific task pattern.
    ENVIRONMENT - Bound to an external system, URL, website, or host.
    CAPABILITY  - Bound to a specific capability execution path.
    """
    USER = "USER"
    PROJECT = "PROJECT"
    TASK = "TASK"
    ENVIRONMENT = "ENVIRONMENT"
    CAPABILITY = "CAPABILITY"


class FeedbackType(str, Enum):
    """Classification of user feedback on an agent interaction."""
    CORRECTION = "CORRECTION"
    POSITIVE = "POSITIVE"
    NEGATIVE = "NEGATIVE"


class UserFeedback(BaseModel):
    """Structured user feedback on a task execution."""
    type: FeedbackType
    message: str
    target: Optional[str] = None
    timestamp: float = Field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "type": self.type.value,
            "message": self.message,
            "target": self.target,
            "timestamp": self.timestamp,
        }


# Sensitive keys for security and privacy protection
_SENSITIVE_KEY_PATTERN = re.compile(
    r"(password|token|secret|api[_-]?key|cookie|auth|credentials?|private[_-]?key)",
    re.IGNORECASE,
)


def sanitize_sensitive_data(obj: Any) -> Any:
    """
    Recursively scrubs credentials, secrets, tokens, and sensitive headers
    to prevent accidental credential leakage into experience memory.
    """
    if isinstance(obj, dict):
        cleaned: Dict[str, Any] = {}
        for k, v in obj.items():
            if _SENSITIVE_KEY_PATTERN.search(str(k)):
                cleaned[k] = "[REDACTED]"
            else:
                cleaned[k] = sanitize_sensitive_data(v)
        return cleaned
    elif isinstance(obj, list):
        return [sanitize_sensitive_data(elem) for elem in obj]
    elif isinstance(obj, str):
        # Scrub Bearer tokens or AWS-style keys if they appear in text
        if re.search(r"(Bearer\s+[A-Za-z0-9\-._~+/]+=*)", obj, re.IGNORECASE):
            return re.sub(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+", r"\1[REDACTED]", obj, flags=re.IGNORECASE)
        return obj
    return obj


class ExperienceRecord(BaseModel):
    """
    Structured representation of reusable knowledge derived from completed tasks.
    """
    id: str = Field(default_factory=lambda: f"EXP_{uuid.uuid4().hex[:10]}")
    task_signature: str
    task_description: str
    context: Dict[str, Any] = Field(default_factory=dict)
    actions: List[Any] = Field(default_factory=list)
    observations: List[Any] = Field(default_factory=list)
    outcome: Dict[str, Any] = Field(default_factory=dict)
    user_feedback: Optional[Dict[str, Any]] = None
    lessons: List[str] = Field(default_factory=list)
    scope: ExperienceScope = ExperienceScope.TASK
    scope_id: Optional[str] = None
    confidence: float = 0.8
    status: ExperienceStatus = ExperienceStatus.CANDIDATE
    source: str = "reflection_engine"
    evidence: List[str] = Field(default_factory=list)
    supersedes: Optional[str] = None
    created_at: float = Field(default_factory=time.time)
    updated_at: float = Field(default_factory=time.time)
    last_used_at: Optional[float] = None
    use_count: int = 0

    def touch(self) -> None:
        self.updated_at = time.time()

    def record_use(self) -> None:
        self.use_count += 1
        self.last_used_at = time.time()
        self.touch()

    def sanitize(self) -> "ExperienceRecord":
        """In-place sanitization of sensitive values in context, actions, observations, and outcome."""
        self.context = sanitize_sensitive_data(self.context)
        self.actions = sanitize_sensitive_data(self.actions)
        self.observations = sanitize_sensitive_data(self.observations)
        self.outcome = sanitize_sensitive_data(self.outcome)
        if self.user_feedback:
            self.user_feedback = sanitize_sensitive_data(self.user_feedback)
        return self

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "task_signature": self.task_signature,
            "task_description": self.task_description,
            "context": self.context,
            "actions": self.actions,
            "observations": self.observations,
            "outcome": self.outcome,
            "user_feedback": self.user_feedback,
            "lessons": self.lessons,
            "scope": self.scope.value,
            "scope_id": self.scope_id,
            "confidence": self.confidence,
            "status": self.status.value,
            "source": self.source,
            "evidence": self.evidence,
            "supersedes": self.supersedes,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "last_used_at": self.last_used_at,
            "use_count": self.use_count,
        }

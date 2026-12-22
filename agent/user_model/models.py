"""
Data models for the User Model in Personal Cognitive Agent (PCA).

Every item of learned knowledge has an explicit status, provenance, category, and scope.
INFERRED knowledge is never automatically treated as CONFIRMED.
"""

import time
import uuid
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class KnowledgeStatus(str, Enum):
    """
    Lifecycle status of a knowledge item.

    OBSERVED   - Directly observed from user interaction or behavior.
    INFERRED   - Believed pattern detected by reasoning; not yet validated.
    CANDIDATE  - Proposed reusable knowledge awaiting user verification.
    CONFIRMED  - Explicitly confirmed by the user. Only confirmed knowledge
                 is treated as authoritative user preferences.
    SUPERSEDED - Previously valid knowledge that has been replaced by newer knowledge.
    """
    OBSERVED = "OBSERVED"
    INFERRED = "INFERRED"
    CANDIDATE = "CANDIDATE"
    CONFIRMED = "CONFIRMED"
    SUPERSEDED = "SUPERSEDED"


class KnowledgeCategory(str, Enum):
    """Semantic domain of the user knowledge."""
    PREFERENCE = "PREFERENCE"
    PROJECT = "PROJECT"
    GOAL = "GOAL"
    HABIT = "HABIT"
    WORKFLOW = "WORKFLOW"
    CONSTRAINT = "CONSTRAINT"
    SAFETY = "SAFETY"


class KnowledgeScope(str, Enum):
    """
    Scope boundary for knowledge application.

    USER        - Universal across all tasks and environments for this user.
    PROJECT     - Bound to a specific project.
    TASK        - Bound to a specific task instance or task type.
    ENVIRONMENT - Bound to an external system, website, or environment.
    CAPABILITY  - Bound to a specific capability (e.g. browser, terminal).
    """
    USER = "USER"
    PROJECT = "PROJECT"
    TASK = "TASK"
    ENVIRONMENT = "ENVIRONMENT"
    CAPABILITY = "CAPABILITY"


class KnowledgeItem(BaseModel):
    """
    Structured representation of a single fact, preference, or constraint
    known about the user or their working environment.
    """
    id: str = Field(default_factory=lambda: f"KN_{uuid.uuid4().hex[:10]}")
    key: str
    value: Any
    category: KnowledgeCategory = KnowledgeCategory.PREFERENCE
    scope: KnowledgeScope = KnowledgeScope.USER
    scope_id: Optional[str] = None  # e.g., domain name or project ID when scope is not USER
    status: KnowledgeStatus = KnowledgeStatus.OBSERVED
    confidence: float = 1.0  # 0.0 to 1.0
    source: str = "direct_observation"
    evidence: List[str] = Field(default_factory=list)
    supersedes: Optional[str] = None  # ID of previous KnowledgeItem that this item replaces
    created_at: float = Field(default_factory=time.time)
    updated_at: float = Field(default_factory=time.time)

    def touch(self) -> None:
        self.updated_at = time.time()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "key": self.key,
            "value": self.value,
            "category": self.category.value,
            "scope": self.scope.value,
            "scope_id": self.scope_id,
            "status": self.status.value,
            "confidence": self.confidence,
            "source": self.source,
            "evidence": self.evidence,
            "supersedes": self.supersedes,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

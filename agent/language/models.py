"""
Data models for the Personal Language Understanding layer in Personal Cognitive Agent (PCA).

Represents natural user utterances in a structured, canonical, language-independent form.
"""

from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class CanonicalIntent(str, Enum):
    """Normalized intent categories supported by PCA capabilities."""
    OPEN = "OPEN"
    SEARCH = "SEARCH"
    FIND = "FIND"
    READ = "READ"
    DOWNLOAD = "DOWNLOAD"
    MOVE = "MOVE"
    COPY = "COPY"
    DELETE = "DELETE"
    CREATE = "CREATE"
    RUN = "RUN"
    CHECK = "CHECK"
    COMPARE = "COMPARE"
    NAVIGATE = "NAVIGATE"
    UNKNOWN = "UNKNOWN"


class LanguageStyle(str, Enum):
    """Detected conversational style."""
    FORMAL = "formal"
    CASUAL = "casual"
    SLANG = "slang"
    MIXED = "mixed"


class ResolutionSource(str, Enum):
    """Provenance of the resolved intent, target, or entity."""
    DIRECT = "direct"
    NORMALIZED = "normalized"
    CONTEXTUAL = "contextual"
    USER_MODEL = "user_model"
    EXPERIENCE = "experience"
    APPLICATION_DISCOVERY = "application_discovery"
    INFERRED = "inferred"


class CanonicalEntity(BaseModel):
    """An entity (application, path, URL, file, query) extracted from natural language."""
    name: str
    entity_type: str  # "application", "website", "file", "folder", "repository", "query", "command"
    resolved_value: Optional[str] = None
    confidence: float = 1.0
    metadata: Dict[str, Any] = Field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "entity_type": self.entity_type,
            "resolved_value": self.resolved_value,
            "confidence": self.confidence,
            "metadata": self.metadata,
        }


class CanonicalTask(BaseModel):
    """
    Stable internal representation of a task interpreted from natural language.
    Downstream planning and capability selection operate on this representation.
    """
    intent: CanonicalIntent = CanonicalIntent.UNKNOWN
    target: Optional[str] = None
    raw_text: str
    normalized_text: str = ""
    entities: List[CanonicalEntity] = Field(default_factory=list)
    constraints: List[str] = Field(default_factory=list)
    references: Dict[str, Any] = Field(default_factory=dict)
    language: str = "en"  # "en", "id", "mixed"
    style: str = "formal"  # "formal", "casual", "slang", "mixed"
    confidence: float = 1.0
    ambiguity: bool = False
    ambiguity_candidates: List[str] = Field(default_factory=list)
    resolution_source: Optional[str] = None
    sub_tasks: List[Dict[str, Any]] = Field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "intent": self.intent.value,
            "target": self.target,
            "raw_text": self.raw_text,
            "normalized_text": self.normalized_text,
            "entities": [e.to_dict() for e in self.entities],
            "constraints": self.constraints,
            "references": self.references,
            "language": self.language,
            "style": self.style,
            "confidence": self.confidence,
            "ambiguity": self.ambiguity,
            "ambiguity_candidates": self.ambiguity_candidates,
            "resolution_source": self.resolution_source,
            "sub_tasks": self.sub_tasks,
        }

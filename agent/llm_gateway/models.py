"""
Data models and schemas for LLM Gateway and provider interactions.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class LLMRuntimeMode(str, Enum):
    DISABLED = "disabled"
    REMOTE = "remote"
    LOCAL = "local"


@dataclass
class LLMSubtaskSpec:
    id: int
    description: str
    capability: str
    action: str
    target: Optional[str] = None
    parameters: Dict[str, Any] = field(default_factory=dict)
    depends_on: List[int] = field(default_factory=list)
    condition: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "description": self.description,
            "capability": self.capability,
            "action": self.action,
            "target": self.target,
            "parameters": self.parameters,
            "depends_on": self.depends_on,
            "condition": self.condition,
        }


@dataclass
class LLMPlanOutput:
    user_goal: str
    requested_actions: List[str]
    subtasks: List[LLMSubtaskSpec]
    reasoning: Optional[str] = None
    raw_response: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "user_goal": self.user_goal,
            "requested_actions": self.requested_actions,
            "subtasks": [s.to_dict() for s in self.subtasks],
            "reasoning": self.reasoning,
        }


@dataclass
class LLMRequest:
    user_prompt: str
    context: Dict[str, Any] = field(default_factory=dict)
    temperature: float = 0.0
    max_tokens: int = 1024


@dataclass
class LLMResponse:
    success: bool
    plan: Optional[LLMPlanOutput] = None
    error: Optional[str] = None
    provider: Optional[str] = None
    latency_ms: float = 0.0
    tokens_used: int = 0

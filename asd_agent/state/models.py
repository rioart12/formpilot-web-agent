"""
Formal Data Models for Active State-Effect Discovery (ASD-Agent)
Represents state, observations, actions, deltas, and causal dependency edges.
"""

from enum import Enum
from typing import Dict, List, Tuple, Any, Optional
from pydantic import BaseModel, Field


class TaxonomyEffect(str, Enum):
    REVEALS = "REVEALS"
    HIDES = "HIDES"
    ENABLES = "ENABLES"
    DISABLES = "DISABLES"
    REQUIRES = "REQUIRES"
    UNREQUIRES = "UNREQUIRES"
    CHANGES_OPTIONS = "CHANGES_OPTIONS"
    CHANGES_VALIDATION = "CHANGES_VALIDATION"
    MUTATES_VALUE = "MUTATES_VALUE"
    BRANCHES_WORKFLOW = "BRANCHES_WORKFLOW"


class FormFieldState(BaseModel):
    field_id: str
    tag: str
    role: str = ""
    label: str = ""
    visible: bool = True
    enabled: bool = True
    required: bool = False
    value: str = ""
    options: List[str] = Field(default_factory=list)
    validation_message: str = ""
    selector: str = ""


class FormObservation(BaseModel):
    url: str = ""
    fields: Dict[str, FormFieldState] = Field(default_factory=dict)
    active_alerts: List[str] = Field(default_factory=list)
    timestamp: float = 0.0


class Action(BaseModel):
    op: str  # fill, select, click, toggle, clear, next, back, submit
    target: str  # field_id or selector
    value: str = ""
    is_safe: bool = True
    action_type: str = "execution"  # execution, exploration, restoration
    rationale: str = ""


class DependencyEdge(BaseModel):
    source: str
    condition_operator: str = "EQUALS"
    condition_value: str = ""
    action_op: str = "select"
    effect: TaxonomyEffect
    target: str
    context: Dict[str, Any] = Field(default_factory=dict)
    evidence_level: int = 1  # 1 to 5 as per formal hierarchy
    confidence: float = 1.0
    is_reversible: bool = True


class StateDelta(BaseModel):
    revealed_fields: List[str] = Field(default_factory=list)
    hidden_fields: List[str] = Field(default_factory=list)
    enabled_fields: List[str] = Field(default_factory=list)
    disabled_fields: List[str] = Field(default_factory=list)
    required_added: List[str] = Field(default_factory=list)
    required_removed: List[str] = Field(default_factory=list)
    options_mutated: List[Tuple[str, List[str], List[str]]] = Field(default_factory=list)  # (field_id, old, new)
    validation_mutated: List[Tuple[str, str, str]] = Field(default_factory=list)  # (field_id, old, new)
    alerts_added: List[str] = Field(default_factory=list)
    alerts_removed: List[str] = Field(default_factory=list)

    def has_semantic_changes(self) -> bool:
        return bool(
            self.revealed_fields
            or self.hidden_fields
            or self.enabled_fields
            or self.disabled_fields
            or self.required_added
            or self.required_removed
            or self.options_mutated
            or self.validation_mutated
            or self.alerts_added
            or self.alerts_removed
        )

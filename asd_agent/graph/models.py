"""
Data Models for Stage 9: Empirical Learned Behavioral Graph
Represents empirical evidence, edge statuses, and causal graph structures.
Strictly requires empirical evidence (evidence_level >= 1).
"""

import hashlib
import json
from enum import Enum
from typing import Dict, List, Any, Optional
from pydantic import BaseModel, Field

from asd_agent.state.models import Action, TaxonomyEffect


class EdgeStatus(str, Enum):
    CANDIDATE = "CANDIDATE"      # Unverified hypothesis (never enters empirical graph as confirmed)
    OBSERVED = "OBSERVED"        # Supported by at least one deterministic browser observation
    CONFIRMED = "CONFIRMED"      # Verified by repeated trials or explicit deterministic transition
    CONFLICTED = "CONFLICTED"    # Contradictory transitions observed under equivalent context


class EmpiricalEvidence(BaseModel):
    """Immutable audit record of a single empirical state-effect observation."""
    evidence_id: str
    run_id: str = ""
    step: int = 0
    action: Action
    before_observation_hash: str
    after_observation_hash: str
    delta_summary: Dict[str, Any] = Field(default_factory=dict)
    effect: TaxonomyEffect
    target: str
    context_snapshot: Dict[str, str] = Field(default_factory=dict)
    evidence_level: int = Field(ge=1, description="Must be >= 1 (empirical browser evidence only)")
    evidence_source: str = "deterministic_browser_delta"
    timestamp: float = 0.0


class EmpiricalEdge(BaseModel):
    """An empirically supported causal relationship in the learned behavioral graph."""
    edge_id: str
    source: str
    condition_operator: str = "EQUALS"
    condition_value: str
    action_op: str
    effect: TaxonomyEffect
    target: str
    context_fingerprint: str = "GLOBAL"
    context_snapshot: Dict[str, str] = Field(default_factory=dict)
    status: EdgeStatus = EdgeStatus.OBSERVED
    observation_count: int = 1
    first_observed_step: int = 0
    last_observed_step: int = 0
    evidence_history: List[EmpiricalEvidence] = Field(default_factory=list)

    @classmethod
    def compute_edge_id(
        cls,
        source: str,
        condition_op: str,
        condition_val: str,
        action_op: str,
        effect: TaxonomyEffect,
        target: str,
        context_fingerprint: str = "GLOBAL",
    ) -> str:
        """Computes deterministic edge identity incorporating context, condition, and action."""
        raw = f"{source}:{condition_op}:{condition_val}:{action_op}:{effect.value}:{target}:{context_fingerprint}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

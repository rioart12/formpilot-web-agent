"""
Data Models for LLM Semantic Hypothesis Generation (Stage 5)
Strictly separates unverified semantic hypotheses from deterministic evidence.
"""

from typing import Dict, List, Any, Optional
from pydantic import BaseModel, Field
from asd_agent.state.models import FormObservation, DependencyEdge, TaxonomyEffect


class CandidateProbe(BaseModel):
    """An exploratory candidate action proposed by semantic reasoning."""
    target_field_id: str
    action_op: str = "select"  # select, fill, toggle, click
    probe_value: str
    intended_effect: TaxonomyEffect = TaxonomyEffect.REVEALS
    target_goal_field: str  # Missing profile attribute expected to be unlocked
    semantic_relevance_prior: float = Field(
        ge=0.0, le=1.0, description="Prior belief P_prior(target_field -> target_goal_field)"
    )
    rationale: str = ""
    is_safe: bool = True


class HypothesisGenerationRequest(BaseModel):
    """Input payload to the LLM Semantic Hypothesis Generator."""
    observation: FormObservation
    user_profile: Dict[str, Any]
    target_missing_fields: List[str]
    existing_verified_edges: List[DependencyEdge] = Field(default_factory=list)


class HypothesisGenerationResult(BaseModel):
    """Output payload from the LLM Semantic Hypothesis Generator.
    
    Guarantees strict separation:
    - candidate_probes: action suggestions for exploration
    - hypothesized_edges: unverified edges (evidence_level=0, is_verified=False)
    """
    candidate_probes: List[CandidateProbe] = Field(default_factory=list)
    hypothesized_edges: List[DependencyEdge] = Field(default_factory=list)
    raw_llm_response: str = ""

    def validate_strict_separation(self) -> bool:
        """Enforces that no hypothesized edge carries empirical evidence level."""
        for edge in self.hypothesized_edges:
            if edge.evidence_level > 0:
                return False
        return True

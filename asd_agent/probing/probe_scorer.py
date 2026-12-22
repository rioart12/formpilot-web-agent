"""
Probe Scorer for ASD-Agent (Stage 8)
Computes empirical multi-component acquisition scores across 6 ablation modes (S0–S5).
Does NOT claim mathematical optimality; implements a risk-aware acquisition heuristic.
"""

import math
from enum import Enum
from typing import Dict, List, Any, Optional, Set, Tuple
from pydantic import BaseModel, Field

from asd_agent.state.models import Action, FormObservation, DependencyEdge
from asd_agent.probing.models import CandidateProbe, HypothesisGenerationResult
from asd_agent.probing.risk_estimator import RiskEstimator


class AblationMode(str, Enum):
    S0_RANDOM = "S0_RANDOM"
    S1_SEMANTIC_ONLY = "S1_SEMANTIC_ONLY"
    S2_UNCERTAINTY_ONLY = "S2_UNCERTAINTY_ONLY"
    S3_INFO_GAIN_ONLY = "S3_INFO_GAIN_ONLY"
    S4_INFO_GAIN_RISK = "S4_INFO_GAIN_RISK"
    S5_FULL = "S5_FULL"


class ProbeScoreComponents(BaseModel):
    semantic_relevance: float = 0.0
    target_relevance: float = 0.0
    estimated_information_gain: float = 0.0
    uncertainty: float = 0.0
    risk: float = 0.0
    cost: float = 0.0
    budget_penalty: float = 0.0
    redundancy_penalty: float = 0.0
    total_score: float = 0.0


class ScoredProbe(BaseModel):
    action: Action
    score: float
    components: ProbeScoreComponents


def binary_entropy(p: float) -> float:
    """Calculates Shannon entropy for binary hypothesis belief p."""
    if p <= 0.0 or p >= 1.0:
        return 0.0
    return -p * math.log2(p) - (1.0 - p) * math.log2(1.0 - p)


class ProbeScorer:
    """Calculates decomposed acquisition scores for candidate probes."""

    def __init__(
        self,
        risk_estimator: Optional[RiskEstimator] = None,
        w_semantic: float = 0.35,
        w_target: float = 0.35,
        w_ig: float = 0.30,
        lambda_cost: float = 0.15,
        lambda_risk: float = 0.50,
        lambda_budget: float = 0.25,
        lambda_redundant: float = 0.80,
    ):
        self.risk_estimator = risk_estimator or RiskEstimator()
        self.w_semantic = w_semantic
        self.w_target = w_target
        self.w_ig = w_ig
        self.lambda_cost = lambda_cost
        self.lambda_risk = lambda_risk
        self.lambda_budget = lambda_budget
        self.lambda_redundant = lambda_redundant

    def score_candidate(
        self,
        action: Action,
        observation: FormObservation,
        user_profile: Dict[str, Any],
        target_missing_fields: List[str],
        hypotheses: Optional[HypothesisGenerationResult] = None,
        verified_edges: Optional[List[DependencyEdge]] = None,
        probed_history: Optional[Set[Tuple[str, str]]] = None,
        step_count: int = 0,
        probe_count: int = 0,
        max_steps: int = 40,
        max_probes: int = 12,
        mode: AblationMode = AblationMode.S5_FULL,
    ) -> ScoredProbe:
        """Computes decomposed score for action a under ablation mode."""
        # 1. Semantic Prior P_prior(a)
        semantic_prior = 0.10
        matching_probe: Optional[CandidateProbe] = None
        if hypotheses and hypotheses.candidate_probes:
            for p in hypotheses.candidate_probes:
                if p.target_field_id.lstrip("#") == action.target and str(p.probe_value) == str(action.value):
                    semantic_prior = p.semantic_relevance_prior
                    matching_probe = p
                    break

        # 2. Target Relevance: Does this probe unlock or match user profile targets?
        target_rel = 0.20
        if matching_probe and matching_probe.target_goal_field in target_missing_fields:
            target_rel = 1.00
        elif action.target in target_missing_fields:
            target_rel = 0.90
        elif action.target in user_profile:
            target_rel = 0.60

        # 3. Estimated Information Gain and Uncertainty
        # Check if already verified
        already_verified = False
        if verified_edges:
            for edge in verified_edges:
                if edge.source == action.target and edge.condition_value == action.value:
                    already_verified = True
                    break

        ent = binary_entropy(semantic_prior)
        unc = 4.0 * semantic_prior * (1.0 - semantic_prior)  # normalized variance [0, 1]

        if already_verified:
            # Empirical evidence already exists; entropy collapsed!
            est_ig = 0.0
            unc = 0.0
        else:
            est_ig = round(semantic_prior * ent, 4)

        # 4. Operational Risk
        risk_res = self.risk_estimator.estimate_risk(action, observation)
        risk_score = risk_res.total_risk

        # 5. Cost
        # Restoration required if probe value != user profile value
        profile_val = str(user_profile.get(action.target, ""))
        needs_restore = bool(profile_val and profile_val != action.value)
        action_cost = 1.0 + (0.5 if needs_restore else 0.0)

        # 6. Budget Penalty
        step_ratio = min(1.0, step_count / max(1, max_steps))
        probe_ratio = min(1.0, probe_count / max(1, max_probes))
        budget_pen = round((step_ratio + probe_ratio) / 2.0, 4)

        # 7. Redundancy Penalty
        is_redundant = (
            probed_history is not None
            and (action.target, action.value) in probed_history
        )
        redundancy_pen = 1.0 if is_redundant else 0.0

        # Compute Total Score by Ablation Mode
        if mode == AblationMode.S0_RANDOM:
            total_score = 1.0
        elif mode == AblationMode.S1_SEMANTIC_ONLY:
            total_score = semantic_prior
        elif mode == AblationMode.S2_UNCERTAINTY_ONLY:
            total_score = unc
        elif mode == AblationMode.S3_INFO_GAIN_ONLY:
            total_score = (
                self.w_semantic * semantic_prior
                + self.w_target * target_rel
                + self.w_ig * est_ig
                - self.lambda_cost * action_cost
            )
        elif mode == AblationMode.S4_INFO_GAIN_RISK:
            total_score = (
                self.w_semantic * semantic_prior
                + self.w_target * target_rel
                + self.w_ig * est_ig
                - self.lambda_cost * action_cost
                - self.lambda_risk * risk_score
            )
        else:  # S5_FULL
            total_score = (
                self.w_semantic * semantic_prior
                + self.w_target * target_rel
                + self.w_ig * est_ig
                - self.lambda_cost * action_cost
                - self.lambda_risk * risk_score
                - self.lambda_budget * budget_pen
                - self.lambda_redundant * redundancy_pen
            )

        components = ProbeScoreComponents(
            semantic_relevance=round(semantic_prior, 4),
            target_relevance=round(target_rel, 4),
            estimated_information_gain=round(est_ig, 4),
            uncertainty=round(unc, 4),
            risk=round(risk_score, 4),
            cost=round(action_cost, 4),
            budget_penalty=round(budget_pen, 4),
            redundancy_penalty=round(redundancy_pen, 4),
            total_score=round(total_score, 4),
        )

        return ScoredProbe(action=action, score=round(total_score, 4), components=components)

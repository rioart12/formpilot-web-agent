"""
Stage 8: Risk-Aware Active Probe Selector for ASD-Agent
Orchestrates candidate generation, risk estimation, and multi-component probe scoring.
Strictly separates hypothesis priors from empirical evidence and blocks high-risk actions.
"""

import random
from typing import Dict, List, Any, Optional, Set, Tuple
from pydantic import BaseModel, Field

from asd_agent.state.models import Action, FormObservation, DependencyEdge
from asd_agent.probing.models import HypothesisGenerationResult
from asd_agent.probing.candidate_generator import CandidateGenerator
from asd_agent.probing.risk_estimator import RiskEstimator
from asd_agent.probing.probe_scorer import (
    ProbeScorer,
    ScoredProbe,
    ProbeScoreComponents,
    AblationMode,
)
from asd_agent.telemetry.run_logger import RunLogger


class ProbeSelectionResult(BaseModel):
    """Output payload from ProbeSelector with complete scoring audit components."""
    selected_action: Action
    score: float
    components: ProbeScoreComponents
    selection_reason: str
    ablation_mode: AblationMode
    hypothesis_source: str = "stage5_llm"
    ground_truth_accessed: bool = False


class ProbeSelector:
    """Risk-aware acquisition policy selecting optimal exploratory probes."""

    def __init__(
        self,
        candidate_generator: Optional[CandidateGenerator] = None,
        risk_estimator: Optional[RiskEstimator] = None,
        probe_scorer: Optional[ProbeScorer] = None,
        logger: Optional[RunLogger] = None,
    ):
        self.candidate_generator = candidate_generator or CandidateGenerator()
        self.risk_estimator = risk_estimator or RiskEstimator()
        self.probe_scorer = probe_scorer or ProbeScorer(risk_estimator=self.risk_estimator)
        self.logger = logger
        self.probed_history: Set[Tuple[str, str]] = set()

    def select_probe(
        self,
        observation: FormObservation,
        user_profile: Dict[str, Any],
        target_missing_fields: List[str],
        hypotheses: Optional[HypothesisGenerationResult] = None,
        existing_verified_edges: Optional[List[DependencyEdge]] = None,
        step_count: int = 0,
        probe_count: int = 0,
        max_steps: int = 40,
        max_probes: int = 12,
        ablation_mode: AblationMode = AblationMode.S5_FULL,
        random_seed: int = 42,
    ) -> Optional[ProbeSelectionResult]:
        """
        Evaluates and selects the next exploratory action.
        Returns ProbeSelectionResult or None if budgets are exhausted or no safe probes exist.
        """
        # 1. Budget Guards
        if step_count >= max_steps:
            return None
        if probe_count >= max_probes:
            return None

        # 2. Generate Legal Candidate Actions
        candidates = self.candidate_generator.generate_candidates(
            observation=observation,
            user_profile=user_profile,
            hypotheses=hypotheses,
        )
        if not candidates:
            return None

        # 3. Handle S0_RANDOM baseline mode
        if ablation_mode == AblationMode.S0_RANDOM:
            rng = random.Random(random_seed + probe_count)
            safe_candidates = [
                c for c in candidates
                if self.risk_estimator.is_acceptable_for_probing(
                    self.risk_estimator.estimate_risk(c, observation).total_risk
                )
            ]
            if not safe_candidates:
                return None
            chosen = rng.choice(safe_candidates)
            scored = self.probe_scorer.score_candidate(
                action=chosen,
                observation=observation,
                user_profile=user_profile,
                target_missing_fields=target_missing_fields,
                hypotheses=hypotheses,
                verified_edges=existing_verified_edges,
                probed_history=self.probed_history,
                mode=AblationMode.S0_RANDOM,
            )
            self.probed_history.add((chosen.target, chosen.value))
            return ProbeSelectionResult(
                selected_action=chosen,
                score=1.0,
                components=scored.components,
                selection_reason="Random uniform selection (S0 baseline)",
                ablation_mode=AblationMode.S0_RANDOM,
            )

        # 4. Score all safe candidates
        scored_candidates: List[ScoredProbe] = []
        for cand in candidates:
            # Deterministic Risk Filter: strictly disallow high-risk probes
            risk_info = self.risk_estimator.estimate_risk(cand, observation)
            if not self.risk_estimator.is_acceptable_for_probing(risk_info.total_risk):
                continue

            sp = self.probe_scorer.score_candidate(
                action=cand,
                observation=observation,
                user_profile=user_profile,
                target_missing_fields=target_missing_fields,
                hypotheses=hypotheses,
                verified_edges=existing_verified_edges,
                probed_history=self.probed_history,
                step_count=step_count,
                probe_count=probe_count,
                max_steps=max_steps,
                max_probes=max_probes,
                mode=ablation_mode,
            )
            scored_candidates.append(sp)

        if not scored_candidates:
            return None

        # 5. Deterministic Tie-Breaking Sort
        # Highest score first; tie-break by target, op, value
        scored_candidates.sort(
            key=lambda sp: (-sp.score, sp.action.target, sp.action.op, sp.action.value)
        )

        best = scored_candidates[0]
        self.probed_history.add((best.action.target, best.action.value))

        # 6. Formulate Reason
        reason = (
            f"Mode {ablation_mode.value}: Top score {best.score:.3f} "
            f"(Semantic={best.components.semantic_relevance:.2f}, "
            f"TargetRel={best.components.target_relevance:.2f}, "
            f"IG={best.components.estimated_information_gain:.2f}, "
            f"Risk={best.components.risk:.2f})"
        )

        result = ProbeSelectionResult(
            selected_action=best.action,
            score=best.score,
            components=best.components,
            selection_reason=reason,
            ablation_mode=ablation_mode,
            hypothesis_source="stage5_llm" if hypotheses else "none",
            ground_truth_accessed=False,
        )

        # 7. Structured Logging
        if self.logger:
            self.logger._append_line({
                "event": "probe_selection",
                "agent": "ASD_STAGE8",
                "step": step_count,
                "probe": {
                    "op": best.action.op,
                    "target": best.action.target,
                    "value": best.action.value,
                },
                "components": best.components.model_dump(),
                "hypothesis_source": result.hypothesis_source,
                "ground_truth_accessed": False,
            })

        return result

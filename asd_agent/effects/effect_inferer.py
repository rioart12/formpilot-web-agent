"""
Rule-based Effect Inference Engine
Maps an executed action a_t and deterministic state delta Delta O_t to formal taxonomy effects.
Implements Evidence Level 1 (Immediate Delta) and records provenance.
"""

from typing import List, Dict, Any, Optional
from asd_agent.state.models import (
    Action,
    StateDelta,
    DependencyEdge,
    TaxonomyEffect,
    FormObservation,
)


class RuleBasedEffectInferer:
    """Infers causal DependencyEdges from an action and observed semantic delta."""

    @staticmethod
    def infer_effects(
        action: Action,
        delta: StateDelta,
        before_obs: Optional[FormObservation] = None,
        after_obs: Optional[FormObservation] = None,
        evidence_level: int = 1,
    ) -> List[DependencyEdge]:
        edges: List[DependencyEdge] = []

        # 1. REVEALS
        for target in delta.revealed_fields:
            if target == action.target:
                continue
            edges.append(
                DependencyEdge(
                    source=action.target,
                    condition_operator="EQUALS",
                    condition_value=action.value,
                    action_op=action.op,
                    effect=TaxonomyEffect.REVEALS,
                    target=target,
                    evidence_level=evidence_level,
                    confidence=1.0,
                )
            )

        # 2. HIDES
        for target in delta.hidden_fields:
            if target == action.target:
                continue
            edges.append(
                DependencyEdge(
                    source=action.target,
                    condition_operator="EQUALS",
                    condition_value=action.value,
                    action_op=action.op,
                    effect=TaxonomyEffect.HIDES,
                    target=target,
                    evidence_level=evidence_level,
                    confidence=1.0,
                )
            )

        # 3. ENABLES
        for target in delta.enabled_fields:
            edges.append(
                DependencyEdge(
                    source=action.target,
                    condition_operator="EQUALS",
                    condition_value=action.value,
                    action_op=action.op,
                    effect=TaxonomyEffect.ENABLES,
                    target=target,
                    evidence_level=evidence_level,
                    confidence=1.0,
                )
            )

        # 4. DISABLES
        for target in delta.disabled_fields:
            edges.append(
                DependencyEdge(
                    source=action.target,
                    condition_operator="EQUALS",
                    condition_value=action.value,
                    action_op=action.op,
                    effect=TaxonomyEffect.DISABLES,
                    target=target,
                    evidence_level=evidence_level,
                    confidence=1.0,
                )
            )

        # 5. REQUIRES
        for target in delta.required_added:
            edges.append(
                DependencyEdge(
                    source=action.target,
                    condition_operator="EQUALS",
                    condition_value=action.value,
                    action_op=action.op,
                    effect=TaxonomyEffect.REQUIRES,
                    target=target,
                    evidence_level=evidence_level,
                    confidence=1.0,
                )
            )

        # 6. UNREQUIRES
        for target in delta.required_removed:
            edges.append(
                DependencyEdge(
                    source=action.target,
                    condition_operator="EQUALS",
                    condition_value=action.value,
                    action_op=action.op,
                    effect=TaxonomyEffect.UNREQUIRES,
                    target=target,
                    evidence_level=evidence_level,
                    confidence=1.0,
                )
            )

        # 7. CHANGES_OPTIONS
        for target, old_opts, new_opts in delta.options_mutated:
            edges.append(
                DependencyEdge(
                    source=action.target,
                    condition_operator="EQUALS",
                    condition_value=action.value,
                    action_op=action.op,
                    effect=TaxonomyEffect.CHANGES_OPTIONS,
                    target=target,
                    context={"old_options": old_opts, "new_options": new_opts},
                    evidence_level=evidence_level,
                    confidence=1.0,
                )
            )

        # 8. CHANGES_VALIDATION
        for target, old_v, new_v in delta.validation_mutated:
            edges.append(
                DependencyEdge(
                    source=action.target,
                    condition_operator="EQUALS",
                    condition_value=action.value,
                    action_op=action.op,
                    effect=TaxonomyEffect.CHANGES_VALIDATION,
                    target=target,
                    context={"old_validation": old_v, "new_validation": new_v},
                    evidence_level=evidence_level,
                    confidence=1.0,
                )
            )

        for alert in delta.alerts_added:
            edges.append(
                DependencyEdge(
                    source=action.target,
                    condition_operator="EQUALS",
                    condition_value=action.value,
                    action_op=action.op,
                    effect=TaxonomyEffect.CHANGES_VALIDATION,
                    target="alert_banner",
                    context={"alert_text": alert},
                    evidence_level=evidence_level,
                    confidence=1.0,
                )
            )

        return edges

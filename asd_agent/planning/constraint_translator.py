"""
Stage 10: Graph-to-Constraint Translator for ASD-Agent
Translates empirical graph edges (Stage 9) into actionable planning constraints.
Applies strict edge-status filtering (OBSERVED/CONFIRMED only), contextual compatibility checks,
and formal semantic rules for all taxonomy effects.
"""

from enum import Enum
from typing import Dict, List, Any, Optional
from pydantic import BaseModel, Field

from asd_agent.graph.models import EmpiricalEdge, EdgeStatus
from asd_agent.graph.behavioral_graph import BehavioralGraph
from asd_agent.state.models import FormObservation, TaxonomyEffect


class ConstraintType(str, Enum):
    PRECONDITION_REVEAL = "PRECONDITION_REVEAL"        # Action can make target visible
    PRECONDITION_ENABLE = "PRECONDITION_ENABLE"        # Action can make target enabled
    RESTRICTION_DISABLE = "RESTRICTION_DISABLE"        # Action makes target disabled/unusable
    REQUIREMENT_MANDATE = "REQUIREMENT_MANDATE"        # Action makes target mandatory
    REVALIDATE_OPTIONS = "REVALIDATE_OPTIONS"          # Action changes target option domain
    REVALIDATE_VALIDATION = "REVALIDATE_VALIDATION"    # Action alters target validation behavior
    WORKFLOW_BRANCH = "WORKFLOW_BRANCH"                # Action controls workflow route branch
    VALUE_MUTATION = "VALUE_MUTATION"                  # Action mutates target field's value


class PlanningConstraint(BaseModel):
    """An actionable constraint derived from an empirically verified graph edge."""
    edge_id: str
    source_field: str
    condition_value: str
    action_op: str
    effect: TaxonomyEffect
    target_field: str
    constraint_type: ConstraintType
    context_matches: bool = True
    is_applicable: bool = True
    status_label: str = "APPLICABLE"
    semantic_rule: str = ""
    edge_status: EdgeStatus = EdgeStatus.OBSERVED


class ConstraintTranslator:
    """Translates empirical graph edges into goal-aware planning constraints."""

    @staticmethod
    def is_context_compatible(edge: EmpiricalEdge, observation: FormObservation) -> bool:
        """
        Verifies whether the edge's required context snapshot matches current form observation.
        If any contextual field's current value diverges from edge snapshot, context does not match.
        """
        if not edge.context_snapshot:
            return True

        for ctx_fid, ctx_val in edge.context_snapshot.items():
            field = observation.fields.get(ctx_fid)
            if field is None:
                continue
            # If field is visible and has a value differing from the snapshot, context is incompatible
            if field.visible and field.value and field.value != ctx_val:
                return False

        return True

    @classmethod
    def translate_edge(
        cls, edge: EmpiricalEdge, observation: FormObservation
    ) -> Optional[PlanningConstraint]:
        """
        Translates a single EmpiricalEdge into a PlanningConstraint.
        Strict invariant:
        - Only OBSERVED and CONFIRMED edges produce factual planning constraints.
        - CANDIDATE and CONFLICTED edges are ignored as factual planning constraints.
        - Context must be compatible with current form state.
        """
        # Section 6: Ignore CANDIDATE and CONFLICTED edges
        if edge.status not in (EdgeStatus.OBSERVED, EdgeStatus.CONFIRMED):
            return None

        # Section 5: Check context compatibility
        context_compatible = cls.is_context_compatible(edge, observation)
        if not context_compatible:
            return PlanningConstraint(
                edge_id=edge.edge_id,
                source_field=edge.source,
                condition_value=edge.condition_value,
                action_op=edge.action_op,
                effect=edge.effect,
                target_field=edge.target,
                constraint_type=ConstraintType.PRECONDITION_REVEAL,
                context_matches=False,
                is_applicable=False,
                status_label="EDGE_NOT_APPLICABLE",
                semantic_rule="Context mismatch with current observation",
                edge_status=edge.status,
            )

        effect_to_constraint_type = {
            TaxonomyEffect.REVEALS: (
                ConstraintType.PRECONDITION_REVEAL,
                f"Executing {edge.action_op}({edge.source}, '{edge.condition_value}') can reveal target '{edge.target}'. "
                f"Note: target is NOT assumed available until verified by browser observation.",
            ),
            TaxonomyEffect.ENABLES: (
                ConstraintType.PRECONDITION_ENABLE,
                f"Executing {edge.action_op}({edge.source}, '{edge.condition_value}') can enable target '{edge.target}'.",
            ),
            TaxonomyEffect.DISABLES: (
                ConstraintType.RESTRICTION_DISABLE,
                f"Executing {edge.action_op}({edge.source}, '{edge.condition_value}') may disable target '{edge.target}'.",
            ),
            TaxonomyEffect.REQUIRES: (
                ConstraintType.REQUIREMENT_MANDATE,
                f"In context where {edge.source}='{edge.condition_value}', target '{edge.target}' becomes mandatory.",
            ),
            TaxonomyEffect.UNREQUIRES: (
                ConstraintType.REQUIREMENT_MANDATE,
                f"In context where {edge.source}='{edge.condition_value}', target '{edge.target}' becomes optional.",
            ),
            TaxonomyEffect.CHANGES_OPTIONS: (
                ConstraintType.REVALIDATE_OPTIONS,
                f"Executing {edge.action_op}({edge.source}, '{edge.condition_value}') mutates options for '{edge.target}'. "
                f"Any planned value for '{edge.target}' must be revalidated against new options.",
            ),
            TaxonomyEffect.CHANGES_VALIDATION: (
                ConstraintType.REVALIDATE_VALIDATION,
                f"Executing {edge.action_op}({edge.source}, '{edge.condition_value}') alters validation rules for '{edge.target}'. "
                f"Target '{edge.target}' must be revalidated.",
            ),
            TaxonomyEffect.BRANCHES_WORKFLOW: (
                ConstraintType.WORKFLOW_BRANCH,
                f"Setting {edge.source}='{edge.condition_value}' branches workflow step or destination.",
            ),
            TaxonomyEffect.MUTATES_VALUE: (
                ConstraintType.VALUE_MUTATION,
                f"Setting {edge.source}='{edge.condition_value}' mutates value of '{edge.target}'. "
                f"Goal status of '{edge.target}' must be re-evaluated.",
            ),
            TaxonomyEffect.HIDES: (
                ConstraintType.RESTRICTION_DISABLE,
                f"Setting {edge.source}='{edge.condition_value}' hides '{edge.target}'.",
            ),
        }

        ctype, rule = effect_to_constraint_type.get(
            edge.effect,
            (ConstraintType.PRECONDITION_REVEAL, f"Effect {edge.effect.value} on {edge.target}"),
        )

        return PlanningConstraint(
            edge_id=edge.edge_id,
            source_field=edge.source,
            condition_value=edge.condition_value,
            action_op=edge.action_op,
            effect=edge.effect,
            target_field=edge.target,
            constraint_type=ctype,
            context_matches=True,
            is_applicable=True,
            status_label="APPLICABLE",
            semantic_rule=rule,
            edge_status=edge.status,
        )

    @classmethod
    def translate_graph(
        cls, graph: BehavioralGraph, observation: FormObservation
    ) -> List[PlanningConstraint]:
        """Translates all applicable confirmed and observed edges in the graph."""
        constraints: List[PlanningConstraint] = []
        for edge in graph.edges.values():
            c = cls.translate_edge(edge, observation)
            if c is not None:
                constraints.append(c)
        return constraints

    @classmethod
    def get_preconditions_for_target(
        cls, target: str, graph: BehavioralGraph, observation: FormObservation
    ) -> List[PlanningConstraint]:
        """Returns applicable precondition constraints (REVEALS, ENABLES) that can unlock the target."""
        constraints = cls.translate_graph(graph, observation)
        return [
            c for c in constraints
            if c.is_applicable
            and c.target_field == target
            and c.constraint_type in (ConstraintType.PRECONDITION_REVEAL, ConstraintType.PRECONDITION_ENABLE)
        ]

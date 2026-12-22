"""
Stage 10: Action Readiness Classifier & Transparent Heuristic Action Ranker
Classifies candidate actions as READY, BLOCKED, INVALID, or IRRELEVANT.
Ranks ready actions using transparent heuristic:
  U(a) = GoalProgress(a) + DependencySupport(a) - Risk(a) - StepCost(a)
Enforces duplicate action prevention and records complete action attribution.
"""

from enum import Enum
from typing import Dict, List, Any, Optional, Set, Tuple
from pydantic import BaseModel, Field

from asd_agent.state.models import Action, FormObservation, FormFieldState
from asd_agent.planning.goal_tracker import GoalTracker, GoalStatus
from asd_agent.planning.constraint_translator import PlanningConstraint, ConstraintType
from asd_agent.probing.risk_estimator import RiskEstimator


class ActionReadiness(str, Enum):
    READY = "READY"            # Visible, enabled, valid value domain, no blocking preconditions
    BLOCKED = "BLOCKED"        # Hidden, disabled, or pending unfulfilled precondition
    INVALID = "INVALID"        # Value illegal for field options/type, or malformed
    IRRELEVANT = "IRRELEVANT"  # Does not advance any goal or dependency, or duplicate redundant action


class ActionCandidate(BaseModel):
    """A scored candidate action with readiness classification and attribution data."""
    action: Action
    readiness: ActionReadiness
    score: float = 0.0
    goal_affected: str = ""
    supporting_edges: List[str] = Field(default_factory=list)
    current_context: Dict[str, str] = Field(default_factory=dict)
    reason: str = ""
    ground_truth_accessed: bool = False


class ActionRanker:
    """Classifies readiness and ranks candidate execution actions."""

    def __init__(self, risk_estimator: Optional[RiskEstimator] = None):
        self.risk_estimator = risk_estimator or RiskEstimator()

    def classify_action(
        self,
        action: Action,
        observation: FormObservation,
        constraints: List[PlanningConstraint],
        goal_tracker: GoalTracker,
        executed_history: Optional[List[Dict[str, Any]]] = None,
    ) -> ActionCandidate:
        """Classifies the readiness of an individual action."""
        field: Optional[FormFieldState] = observation.fields.get(action.target)

        # 1. Target existence and visibility
        if field is None:
            return ActionCandidate(
                action=action,
                readiness=ActionReadiness.BLOCKED,
                reason=f"Target field '{action.target}' is not present in form observation",
            )

        if not field.visible:
            return ActionCandidate(
                action=action,
                readiness=ActionReadiness.BLOCKED,
                reason=f"Target field '{action.target}' is hidden in current form state",
            )

        # 2. Enabled status
        if not field.enabled:
            return ActionCandidate(
                action=action,
                readiness=ActionReadiness.BLOCKED,
                reason=f"Target field '{action.target}' is disabled in current form state",
            )

        # 3. Value domain validity
        if field.tag == "select" and field.options:
            if action.value not in field.options and action.op == "select":
                return ActionCandidate(
                    action=action,
                    readiness=ActionReadiness.INVALID,
                    reason=f"Value '{action.value}' not in available options {field.options} for '{action.target}'",
                )

        # 4. Check for active blocking/disabling constraints
        for c in constraints:
            if c.is_applicable and c.target_field == action.target:
                if c.constraint_type == ConstraintType.RESTRICTION_DISABLE:
                    return ActionCandidate(
                        action=action,
                        readiness=ActionReadiness.BLOCKED,
                        supporting_edges=[c.edge_id],
                        reason=f"Action blocked by constraint {c.edge_id}: {c.semantic_rule}",
                    )

        # 5. Duplicate check (Section 16)
        if executed_history:
            # Check if this exact action was already executed
            matching_past = [
                h for h in executed_history
                if h.get("action", {}).get("target") == action.target
                and str(h.get("action", {}).get("value")) == str(action.value)
            ]
            if matching_past:
                # If the goal is already satisfied and field value has not changed, mark IRRELEVANT
                if goal_tracker.get_status(action.target) == GoalStatus.SATISFIED:
                    return ActionCandidate(
                        action=action,
                        readiness=ActionReadiness.IRRELEVANT,
                        reason=f"Goal '{action.target}' is already satisfied with value '{action.value}'",
                    )

        return ActionCandidate(
            action=action,
            readiness=ActionReadiness.READY,
            reason="Field is visible, interactable, and value domain is valid",
        )

    def rank_action(
        self,
        candidate: ActionCandidate,
        observation: FormObservation,
        constraints: List[PlanningConstraint],
        goal_tracker: GoalTracker,
    ) -> float:
        """
        Computes transparent score:
        U(a) = GoalProgress(a) + DependencySupport(a) - Risk(a) - StepCost(a)
        """
        if candidate.readiness != ActionReadiness.READY:
            return -100.0

        action = candidate.action

        # 1. Goal Progress
        goal_progress = 0.0
        target_goal_status = goal_tracker.get_status(action.target)

        if target_goal_status in (GoalStatus.AVAILABLE, GoalStatus.INVALIDATED):
            # Directly satisfies an unsatisfied goal
            goal_item = goal_tracker.goals.get(action.target)
            if goal_item and GoalTracker._values_match(action.value, goal_item.target_value):
                goal_progress = 1.0
                field = observation.fields.get(action.target)
                if field and field.required:
                    goal_progress += 0.5
                candidate.goal_affected = action.target
        elif action.target == "submit_btn" or "submit" in action.target.lower():
            if goal_tracker.is_all_satisfied():
                goal_progress = 1.5
                candidate.goal_affected = "FORM_SUBMISSION"
            else:
                goal_progress = -0.5  # Premature submission discouraged

        # 2. Dependency Support: does this action trigger an applicable REVEALS/ENABLES for a BLOCKED goal?
        dependency_support = 0.0
        supporting_edges = []

        blocked_goals = set(goal_tracker.get_blocked_goals())
        for c in constraints:
            if (
                c.is_applicable
                and c.source_field == action.target
                and c.condition_value == action.value
                and c.target_field in blocked_goals
            ):
                if c.constraint_type == ConstraintType.PRECONDITION_REVEAL:
                    dependency_support += 0.8
                    supporting_edges.append(c.edge_id)
                    candidate.goal_affected = f"unlocks_{c.target_field}"
                elif c.constraint_type == ConstraintType.PRECONDITION_ENABLE:
                    dependency_support += 0.6
                    supporting_edges.append(c.edge_id)
                    candidate.goal_affected = f"enables_{c.target_field}"
                elif c.constraint_type == ConstraintType.REQUIREMENT_MANDATE:
                    dependency_support += 0.4
                    supporting_edges.append(c.edge_id)

        candidate.supporting_edges = supporting_edges

        # 3. Operational Risk
        risk = self.risk_estimator.estimate_risk(action, observation).total_risk

        # 4. Step Cost
        step_cost = 0.10

        score = goal_progress + dependency_support - risk - step_cost
        candidate.score = round(score, 4)
        return candidate.score

    def rank_candidates(
        self,
        candidates: List[Action],
        observation: FormObservation,
        constraints: List[PlanningConstraint],
        goal_tracker: GoalTracker,
        executed_history: Optional[List[Dict[str, Any]]] = None,
    ) -> List[ActionCandidate]:
        """Classifies and ranks a list of candidate actions in descending order of score."""
        scored: List[ActionCandidate] = []

        # Current context snapshot
        ctx = {
            fid: f.value for fid, f in observation.fields.items()
            if f.visible and f.value
        }

        for action in candidates:
            classified = self.classify_action(
                action, observation, constraints, goal_tracker, executed_history
            )
            classified.current_context = ctx
            self.rank_action(classified, observation, constraints, goal_tracker)
            scored.append(classified)

        # Sort: READY first, then by score descending
        scored.sort(
            key=lambda c: (1 if c.readiness == ActionReadiness.READY else 0, c.score),
            reverse=True,
        )
        return scored

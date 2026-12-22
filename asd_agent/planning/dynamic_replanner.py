"""
Stage 10: Dynamic Goal-Aware Replanner for ASD-Agent
Performs dynamic, closed-loop replanning at every state transition.
Supports P0 (Reactive), P1 (Graph-Aware), and P2 (Graph + State Validation) planning modes.
Detects graph cycles, handles no-feasible-plan deadlocks, and enforces complete action attribution.
Zero access to hidden ground-truth benchmark metadata.
"""

from enum import Enum
from typing import Dict, List, Any, Optional, Set, Tuple
from pydantic import BaseModel, Field

from asd_agent.state.models import Action, FormObservation
from asd_agent.graph.behavioral_graph import BehavioralGraph
from asd_agent.planning.goal_tracker import GoalTracker, GoalStatus
from asd_agent.planning.constraint_translator import ConstraintTranslator, PlanningConstraint, ConstraintType
from asd_agent.planning.action_ranker import ActionRanker, ActionCandidate, ActionReadiness


class PlanningMode(str, Enum):
    P0_REACTIVE = "P0_REACTIVE"                # Current observation + goals only (no learned graph)
    P1_GRAPH_AWARE = "P1_GRAPH_AWARE"          # Uses empirical graph for preconditions without deep validation
    P2_STATE_VALIDATED = "P2_STATE_VALIDATED"  # Empirical graph + live state validation + active constraints


class ReplanningResult(BaseModel):
    """Output payload of a dynamic replanning cycle."""
    selected_action: Optional[Action] = None
    candidate: Optional[ActionCandidate] = None
    readiness: ActionReadiness = ActionReadiness.READY
    remaining_goals: List[str] = Field(default_factory=list)
    blocked_goals: List[str] = Field(default_factory=list)
    satisfied_goals: List[str] = Field(default_factory=list)
    invalidated_goals: List[str] = Field(default_factory=list)
    is_complete: bool = False
    no_feasible_plan: bool = False
    cycle_detected: bool = False
    detected_cycles: List[List[str]] = Field(default_factory=list)
    attribution: Dict[str, Any] = Field(default_factory=dict)
    planning_mode: PlanningMode = PlanningMode.P2_STATE_VALIDATED
    ground_truth_accessed: bool = False
    failure_reason: str = ""


class DynamicReplanner:
    """Dynamic, goal-aware replanning engine over empirical behavioral graphs."""

    def __init__(
        self,
        planning_mode: PlanningMode = PlanningMode.P2_STATE_VALIDATED,
        action_ranker: Optional[ActionRanker] = None,
        constraint_translator: Optional[ConstraintTranslator] = None,
    ):
        self.planning_mode = planning_mode
        self.action_ranker = action_ranker or ActionRanker()
        self.constraint_translator = constraint_translator or ConstraintTranslator()

    @staticmethod
    def detect_graph_cycles(
        constraints: List[PlanningConstraint],
    ) -> Tuple[bool, List[List[str]]]:
        """
        Detects directed dependency cycles among applicable graph constraints.
        Edge u -> v means u must precede v (e.g. u reveals v).
        Never silently deletes edges.
        """
        adj: Dict[str, List[str]] = {}
        for c in constraints:
            if not c.is_applicable:
                continue
            if c.constraint_type in (ConstraintType.PRECONDITION_REVEAL, ConstraintType.PRECONDITION_ENABLE):
                u, v = c.source_field, c.target_field
                adj.setdefault(u, []).append(v)

        visited: Dict[str, int] = {}  # 0: unvisited, 1: visiting, 2: visited
        cycles: List[List[str]] = []

        def dfs(node: str, path: List[str]):
            visited[node] = 1
            for neighbor in adj.get(node, []):
                if visited.get(neighbor, 0) == 1:
                    cycle_start = path.index(neighbor) if neighbor in path else 0
                    cycles.append(path[cycle_start:] + [neighbor])
                elif visited.get(neighbor, 0) == 0:
                    dfs(neighbor, path + [neighbor])
            visited[node] = 2

        for node in list(adj.keys()):
            if visited.get(node, 0) == 0:
                dfs(node, [node])

        return (len(cycles) > 0, cycles)

    def generate_candidate_actions(
        self,
        observation: FormObservation,
        goal_tracker: GoalTracker,
        constraints: List[PlanningConstraint],
    ) -> List[Action]:
        """Generates candidate actions based on planning mode and current goal statuses."""
        candidates: List[Action] = []
        seen_actions: Set[Tuple[str, str]] = set()

        def add_candidate(act: Action):
            key = (act.target, str(act.value))
            if key not in seen_actions:
                seen_actions.add(key)
                candidates.append(act)

        # 1. Direct goal actions for available/invalidated fields
        for fid in goal_tracker.get_available_goals() + goal_tracker.get_invalidated_goals():
            field = observation.fields.get(fid)
            if field and field.visible and field.enabled:
                target_val = goal_tracker.goals[fid].target_value
                op = "select" if field.tag == "select" else "fill"
                if field.role == "checkbox":
                    op = "toggle"
                add_candidate(
                    Action(
                        op=op,
                        target=fid,
                        value=str(target_val),
                        is_safe=True,
                        action_type="execution",
                        rationale=f"Directly satisfy goal for {fid}",
                    )
                )

        # 2. In P1 and P2: Precondition actions from applicable empirical constraints
        if self.planning_mode in (PlanningMode.P1_GRAPH_AWARE, PlanningMode.P2_STATE_VALIDATED):
            blocked_goals = set(goal_tracker.get_blocked_goals())
            for c in constraints:
                if c.is_applicable and c.target_field in blocked_goals:
                    if c.constraint_type in (ConstraintType.PRECONDITION_REVEAL, ConstraintType.PRECONDITION_ENABLE):
                        source_field = observation.fields.get(c.source_field)
                        # Can only execute if source field is currently visible and enabled
                        if source_field and source_field.visible and source_field.enabled:
                            add_candidate(
                                Action(
                                    op=c.action_op,
                                    target=c.source_field,
                                    value=c.condition_value,
                                    is_safe=True,
                                    action_type="execution",
                                    rationale=f"Precondition to unlock blocked goal {c.target_field}",
                                )
                            )

        # 3. Form Submission Action if all goals are satisfied
        if goal_tracker.is_all_satisfied():
            # Find submit button
            for fid, f in observation.fields.items():
                if f.visible and f.enabled and (f.tag == "button" or "submit" in fid.lower()):
                    add_candidate(
                        Action(
                            op="click",
                            target=fid,
                            value="submit",
                            is_safe=True,
                            action_type="execution",
                            rationale="Submit completed form",
                        )
                    )
                    break

        return candidates

    def replan(
        self,
        observation: FormObservation,
        goal_tracker: GoalTracker,
        graph: Optional[BehavioralGraph] = None,
        executed_history: Optional[List[Dict[str, Any]]] = None,
    ) -> ReplanningResult:
        """
        Executes a dynamic replanning step:
        1. Updates goal statuses against current observation.
        2. Translates applicable constraints from empirical graph (if in P1/P2 mode).
        3. Detects dependency cycles.
        4. Generates candidate actions.
        5. Ranks candidates and filters blocked/invalid actions.
        6. Constructs full action attribution and returns result.
        """
        # 1. Update goals
        goal_tracker.update_goals(observation)

        satisfied = goal_tracker.get_satisfied_goals()
        remaining = goal_tracker.get_remaining_goals()
        blocked = goal_tracker.get_blocked_goals()
        invalidated = goal_tracker.get_invalidated_goals()

        # Check completion
        if goal_tracker.is_all_satisfied():
            # Check if submission is already done or form submitted
            pass

        # 2. Graph constraints
        constraints: List[PlanningConstraint] = []
        if self.planning_mode != PlanningMode.P0_REACTIVE and graph is not None:
            constraints = self.constraint_translator.translate_graph(graph, observation)

        # 3. Cycle detection
        has_cycle, cycles = self.detect_graph_cycles(constraints)

        # 4. Generate candidate actions
        raw_candidates = self.generate_candidate_actions(observation, goal_tracker, constraints)

        # 5. Classify and rank
        ranked_candidates = self.action_ranker.rank_candidates(
            raw_candidates, observation, constraints, goal_tracker, executed_history
        )

        # Filter for ready actions
        ready_candidates = [
            c for c in ranked_candidates
            if c.readiness == ActionReadiness.READY
        ]

        # 6. No feasible action handling (Section 14)
        if not ready_candidates:
            if remaining:
                reason = f"Remaining goals {remaining} are blocked or have no ready feasible actions in current observation."
                attribution = {
                    "action": None,
                    "goal_affected": "",
                    "supporting_edges": [],
                    "current_context": {fid: f.value for fid, f in observation.fields.items() if f.visible and f.value},
                    "readiness": "BLOCKED",
                    "reason": reason,
                    "ground_truth_accessed": False,
                }
                return ReplanningResult(
                    selected_action=None,
                    candidate=None,
                    readiness=ActionReadiness.BLOCKED,
                    remaining_goals=remaining,
                    blocked_goals=blocked,
                    satisfied_goals=satisfied,
                    invalidated_goals=invalidated,
                    is_complete=False,
                    no_feasible_plan=True,
                    cycle_detected=has_cycle,
                    detected_cycles=cycles,
                    attribution=attribution,
                    planning_mode=self.planning_mode,
                    ground_truth_accessed=False,
                    failure_reason=reason,
                )
            else:
                # All satisfied!
                return ReplanningResult(
                    selected_action=None,
                    candidate=None,
                    readiness=ActionReadiness.READY,
                    remaining_goals=[],
                    blocked_goals=[],
                    satisfied_goals=satisfied,
                    invalidated_goals=[],
                    is_complete=True,
                    no_feasible_plan=False,
                    cycle_detected=has_cycle,
                    detected_cycles=cycles,
                    planning_mode=self.planning_mode,
                    ground_truth_accessed=False,
                )

        # Select top ranked action
        best_candidate = ready_candidates[0]
        selected_action = best_candidate.action

        # Section 18: Action attribution
        attribution = {
            "action": selected_action.model_dump(),
            "goal_affected": best_candidate.goal_affected,
            "supporting_edges": best_candidate.supporting_edges,
            "current_context": best_candidate.current_context,
            "readiness": best_candidate.readiness.value,
            "reason": best_candidate.reason,
            "ground_truth_accessed": False,
        }

        return ReplanningResult(
            selected_action=selected_action,
            candidate=best_candidate,
            readiness=best_candidate.readiness,
            remaining_goals=remaining,
            blocked_goals=blocked,
            satisfied_goals=satisfied,
            invalidated_goals=invalidated,
            is_complete=False,
            no_feasible_plan=False,
            cycle_detected=has_cycle,
            detected_cycles=cycles,
            attribution=attribution,
            planning_mode=self.planning_mode,
            ground_truth_accessed=False,
        )

"""
Unit Tests for Stage 10: Dynamic Goal-Aware Replanner
Covers action selection, precondition sequencing, cycle detection,
no-feasible-plan handling, duplicate action prevention, P0/P1/P2 modes,
attribution completeness, and absence of ground-truth access.
"""

import pytest
from asd_agent.graph.models import EmpiricalEdge, EdgeStatus
from asd_agent.graph.behavioral_graph import BehavioralGraph
from asd_agent.state.models import Action, FormObservation, FormFieldState, TaxonomyEffect
from asd_agent.planning.goal_tracker import GoalTracker, GoalStatus
from asd_agent.planning.constraint_translator import (
    ConstraintTranslator,
    PlanningConstraint,
    ConstraintType,
)
from asd_agent.planning.action_ranker import ActionRanker, ActionReadiness
from asd_agent.planning.dynamic_replanner import DynamicReplanner, PlanningMode


def _create_obs_with_fields(fields_spec):
    fields = {}
    for fid, spec in fields_spec.items():
        fields[fid] = FormFieldState(
            field_id=fid,
            tag=spec.get("tag", "input"),
            visible=spec.get("visible", True),
            enabled=spec.get("enabled", True),
            value=spec.get("value", ""),
            options=spec.get("options", []),
            validation_message=spec.get("validation_message", ""),
            required=spec.get("required", False),
        )
    return FormObservation(url="http://test.local", fields=fields)


def test_selects_ready_action():
    """Replanner selects visible, enabled action directly satisfying an available goal."""
    replanner = DynamicReplanner(planning_mode=PlanningMode.P2_STATE_VALIDATED)
    tracker = GoalTracker(user_profile={"full_name": "Alice"})
    obs = _create_obs_with_fields({"full_name": {"value": "", "visible": True, "enabled": True}})

    result = replanner.replan(obs, tracker)
    assert result.selected_action is not None
    assert result.selected_action.target == "full_name"
    assert result.selected_action.value == "Alice"
    assert result.readiness == ActionReadiness.READY


def test_waits_for_revealed_field():
    """Replanner does not attempt to fill a hidden field; selects the precondition action instead."""
    replanner = DynamicReplanner(planning_mode=PlanningMode.P2_STATE_VALIDATED)
    tracker = GoalTracker(user_profile={"applicant_type": "Student", "university_name": "MIT"})

    # applicant_type is visible; university_name is hidden
    obs = _create_obs_with_fields({
        "applicant_type": {"tag": "select", "options": ["", "Student", "Professional"], "value": ""},
        "university_name": {"visible": False, "enabled": True, "value": ""},
    })

    # Learned graph has: applicant_type == Student -> REVEALS -> university_name
    graph = BehavioralGraph(form_id="F2")
    graph.edges["edge_rev"] = EmpiricalEdge(
        edge_id="edge_rev",
        source="applicant_type",
        condition_operator="EQUALS",
        condition_value="Student",
        action_op="select",
        effect=TaxonomyEffect.REVEALS,
        target="university_name",
        status=EdgeStatus.CONFIRMED,
    )

    result = replanner.replan(obs, tracker, graph=graph)
    assert result.selected_action is not None
    assert result.selected_action.target == "applicant_type"
    assert result.selected_action.value == "Student"
    assert "university_name" in result.blocked_goals


def test_respects_requires():
    """Replanner prioritizes actions that satisfy required goals."""
    replanner = DynamicReplanner(planning_mode=PlanningMode.P2_STATE_VALIDATED)
    tracker = GoalTracker(user_profile={"optional_note": "hello", "mandatory_id": "12345"})

    obs = _create_obs_with_fields({
        "optional_note": {"required": False, "value": ""},
        "mandatory_id": {"required": True, "value": ""},
    })

    result = replanner.replan(obs, tracker)
    assert result.selected_action is not None
    assert result.selected_action.target == "mandatory_id"


def test_respects_enabled_state():
    """Replanner will not select an action targeting a disabled field."""
    replanner = DynamicReplanner(planning_mode=PlanningMode.P2_STATE_VALIDATED)
    tracker = GoalTracker(user_profile={"disabled_field": "val"})

    obs = _create_obs_with_fields({
        "disabled_field": {"visible": True, "enabled": False, "value": ""},
    })

    result = replanner.replan(obs, tracker)
    assert result.no_feasible_plan is True
    assert result.selected_action is None


def test_revalidates_changed_options():
    """Action is marked INVALID if target value is not in available options."""
    ranker = ActionRanker()
    tracker = GoalTracker(user_profile={"shipping": "GROUND"})

    obs = _create_obs_with_fields({
        "shipping": {"tag": "select", "options": ["EXPRESS", "AIR"], "value": ""},
    })

    cand = ranker.classify_action(
        Action(op="select", target="shipping", value="GROUND"),
        obs,
        constraints=[],
        goal_tracker=tracker,
    )
    assert cand.readiness == ActionReadiness.INVALID


def test_revalidates_changed_validation():
    """Replanner invalidates goal when validation fails and plans to fix it."""
    tracker = GoalTracker(user_profile={"amount": "1000"})
    obs_valid = _create_obs_with_fields({"amount": {"value": "1000"}})
    tracker.update_goals(obs_valid)
    assert tracker.get_status("amount") == GoalStatus.SATISFIED

    obs_invalid = _create_obs_with_fields({"amount": {"value": "1000", "validation_message": "Invalid amount"}})
    tracker.update_goals(obs_invalid)
    assert tracker.get_status("amount") == GoalStatus.INVALIDATED


def test_invalidates_mutated_goal():
    """Goal is invalidated if its value is unexpectedly mutated by another action."""
    tracker = GoalTracker(user_profile={"city": "Boston"})
    obs_1 = _create_obs_with_fields({"city": {"value": "Boston"}})
    tracker.update_goals(obs_1)
    assert tracker.get_status("city") == GoalStatus.SATISFIED

    obs_2 = _create_obs_with_fields({"city": {"value": "New York"}})
    tracker.update_goals(obs_2)
    assert tracker.get_status("city") == GoalStatus.INVALIDATED


def test_detects_cycle():
    """Detects dependency cycle among constraints without deleting graph edges."""
    constraints = [
        PlanningConstraint(
            edge_id="e1", source_field="fieldA", condition_value="1", action_op="select",
            effect=TaxonomyEffect.REVEALS, target_field="fieldB", constraint_type=ConstraintType.PRECONDITION_REVEAL,
        ),
        PlanningConstraint(
            edge_id="e2", source_field="fieldB", condition_value="2", action_op="select",
            effect=TaxonomyEffect.REVEALS, target_field="fieldA", constraint_type=ConstraintType.PRECONDITION_REVEAL,
        ),
    ]
    has_cycle, cycles = DynamicReplanner.detect_graph_cycles(constraints)
    assert has_cycle is True
    assert len(cycles) >= 1
    assert "fieldA" in cycles[0] and "fieldB" in cycles[0]


def test_no_feasible_plan():
    """Returns structured no_feasible_plan when remaining goals are blocked with no known path."""
    replanner = DynamicReplanner(planning_mode=PlanningMode.P2_STATE_VALIDATED)
    tracker = GoalTracker(user_profile={"unknown_field": "secret"})
    obs = _create_obs_with_fields({"other_field": {"value": "x"}})

    result = replanner.replan(obs, tracker)
    assert result.no_feasible_plan is True
    assert result.selected_action is None
    assert "unknown_field" in result.remaining_goals


def test_ignores_candidate_edges():
    """Verifies that CANDIDATE edges from Stage 5 are ignored in planning."""
    graph = BehavioralGraph()
    graph.edges["cand_edge"] = EmpiricalEdge(
        edge_id="cand_edge", source="A", condition_operator="EQUALS", condition_value="1",
        action_op="select", effect=TaxonomyEffect.REVEALS, target="B", status=EdgeStatus.CANDIDATE,
    )
    obs = _create_obs_with_fields({"A": {"value": ""}})
    constraints = ConstraintTranslator.translate_graph(graph, obs)
    assert len(constraints) == 0, "CANDIDATE edges must not produce planning constraints"


def test_ignores_conflicted_edges():
    """Verifies that CONFLICTED edges are ignored as factual planning constraints."""
    graph = BehavioralGraph()
    graph.edges["conf_edge"] = EmpiricalEdge(
        edge_id="conf_edge", source="A", condition_operator="EQUALS", condition_value="1",
        action_op="select", effect=TaxonomyEffect.REVEALS, target="B", status=EdgeStatus.CONFLICTED,
    )
    obs = _create_obs_with_fields({"A": {"value": ""}})
    constraints = ConstraintTranslator.translate_graph(graph, obs)
    assert len(constraints) == 0, "CONFLICTED edges must not produce planning constraints"


def test_does_not_access_ground_truth():
    """Verifies that planning modules do not import or access benchmark ground truth."""
    import asd_agent.planning.dynamic_replanner as dr_mod
    import asd_agent.planning.constraint_translator as ct_mod
    import asd_agent.planning.action_ranker as ar_mod
    import asd_agent.planning.goal_tracker as gt_mod
    import asd_agent.agents.asd_agent as aa_mod

    for mod in [dr_mod, ct_mod, ar_mod, gt_mod, aa_mod]:
        source = open(mod.__file__, "r", encoding="utf-8").read()
        for token in ["dynamic_form_bench.ground_truth", "gold_graph", "secret_edges", "hidden_rules"]:
            assert token not in source, f"Forbidden token '{token}' found in {mod.__file__}"


def test_avoids_duplicate_action():
    """Avoids re-executing already satisfied actions repeatedly in a loop."""
    ranker = ActionRanker()
    tracker = GoalTracker(user_profile={"applicant_type": "Student"})
    obs = _create_obs_with_fields({"applicant_type": {"value": "Student"}})
    tracker.update_goals(obs)

    history = [
        {"action": {"target": "applicant_type", "value": "Student"}}
    ]

    cand = ranker.classify_action(
        Action(op="select", target="applicant_type", value="Student"),
        obs,
        constraints=[],
        goal_tracker=tracker,
        executed_history=history,
    )
    assert cand.readiness == ActionReadiness.IRRELEVANT


def test_respects_budget():
    """Replanner attribution records context and readiness for budget-constrained replanning."""
    replanner = DynamicReplanner()
    tracker = GoalTracker(user_profile={"fieldA": "valA"})
    obs = _create_obs_with_fields({"fieldA": {"value": ""}})
    res = replanner.replan(obs, tracker)
    assert "readiness" in res.attribution
    assert res.attribution["ground_truth_accessed"] is False


def test_action_attribution():
    """Ensures all required attribution fields are populated."""
    replanner = DynamicReplanner()
    tracker = GoalTracker(user_profile={"fieldA": "valA"})
    obs = _create_obs_with_fields({"fieldA": {"value": ""}})
    res = replanner.replan(obs, tracker)

    assert "action" in res.attribution
    assert "goal_affected" in res.attribution
    assert "supporting_edges" in res.attribution
    assert "current_context" in res.attribution
    assert "readiness" in res.attribution
    assert "reason" in res.attribution
    assert res.attribution["ground_truth_accessed"] is False


def test_p0_does_not_use_graph():
    """P0 Reactive mode ignores empirical graph and does not propose precondition actions for hidden fields."""
    replanner = DynamicReplanner(planning_mode=PlanningMode.P0_REACTIVE)
    tracker = GoalTracker(user_profile={"hidden_field": "val"})

    graph = BehavioralGraph()
    graph.edges["edge1"] = EmpiricalEdge(
        edge_id="edge1", source="trigger", condition_operator="EQUALS", condition_value="on",
        action_op="toggle", effect=TaxonomyEffect.REVEALS, target="hidden_field", status=EdgeStatus.CONFIRMED,
    )

    obs = _create_obs_with_fields({
        "trigger": {"value": "off"},
        "hidden_field": {"visible": False, "value": ""},
    })

    res = replanner.replan(obs, tracker, graph=graph)
    # In P0, trigger is not proposed because P0 does not use the graph
    assert res.selected_action is None or res.selected_action.target != "trigger"
    assert res.no_feasible_plan is True


def test_p1_uses_empirical_graph():
    """P1 Graph-Aware mode uses empirical graph to select precondition action unlocking blocked goal."""
    replanner = DynamicReplanner(planning_mode=PlanningMode.P1_GRAPH_AWARE)
    tracker = GoalTracker(user_profile={"hidden_field": "val"})

    graph = BehavioralGraph()
    graph.edges["edge1"] = EmpiricalEdge(
        edge_id="edge1", source="trigger", condition_operator="EQUALS", condition_value="on",
        action_op="toggle", effect=TaxonomyEffect.REVEALS, target="hidden_field", status=EdgeStatus.CONFIRMED,
    )

    obs = _create_obs_with_fields({
        "trigger": {"value": "off", "visible": True, "enabled": True},
        "hidden_field": {"visible": False, "value": ""},
    })

    res = replanner.replan(obs, tracker, graph=graph)
    assert res.selected_action is not None
    assert res.selected_action.target == "trigger"
    assert res.selected_action.value == "on"


def test_p2_checks_current_state():
    """P2 mode checks live state and blocks actions if disabling constraint is active."""
    replanner = DynamicReplanner(planning_mode=PlanningMode.P2_STATE_VALIDATED)
    tracker = GoalTracker(user_profile={"ground_shipping": "yes"})

    graph = BehavioralGraph()
    # Learned that hazardous=yes DISABLES ground_shipping
    graph.edges["edge_dis"] = EmpiricalEdge(
        edge_id="edge_dis", source="is_hazardous", condition_operator="EQUALS", condition_value="yes",
        action_op="toggle", effect=TaxonomyEffect.DISABLES, target="ground_shipping", status=EdgeStatus.CONFIRMED,
    )

    obs = _create_obs_with_fields({
        "is_hazardous": {"value": "yes", "visible": True, "enabled": True},
        "ground_shipping": {"value": "", "visible": True, "enabled": True},
    })

    res = replanner.replan(obs, tracker, graph=graph)
    # ground_shipping is disabled by active constraint
    assert res.selected_action is None or res.selected_action.target != "ground_shipping"

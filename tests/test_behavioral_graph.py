"""
Unit Tests for Stage 9: Empirical Learned Behavioral Graph
Verifies that the behavioral graph strictly ingests empirical evidence,
rejects unverified semantic hypotheses, maintains full audit provenance,
handles conflict/contradiction transitions, provides deterministic serialization,
and contains no ground-truth benchmark access.
"""

import sys
import pytest

from asd_agent.graph.models import EdgeStatus, EmpiricalEvidence, EmpiricalEdge
from asd_agent.graph.behavioral_graph import BehavioralGraph
from asd_agent.state.models import Action, FormObservation, FormFieldState, StateDelta, TaxonomyEffect


def _create_sample_observation(field_values=None):
    fields = {
        "applicant_type": FormFieldState(
            field_id="applicant_type",
            tag="select",
            visible=True,
            enabled=True,
            value=field_values.get("applicant_type", "Student") if field_values else "Student",
        ),
        "citizenship": FormFieldState(
            field_id="citizenship",
            tag="select",
            visible=True,
            enabled=True,
            value=field_values.get("citizenship", "Domestic") if field_values else "Domestic",
        ),
        "student_id": FormFieldState(
            field_id="student_id",
            tag="input",
            visible=field_values.get("student_id_visible", False) if field_values else False,
            enabled=True,
            required=field_values.get("student_id_required", False) if field_values else False,
        ),
    }
    return FormObservation(url="http://test.local/form", fields=fields)


def test_graph_accepts_empirical_evidence():
    """Verifies that empirical evidence (evidence_level=1) is accepted and creates edges/vertices."""
    graph = BehavioralGraph(form_id="F2_SCHOLARSHIP", confirmation_threshold=1)
    before_obs = _create_sample_observation({"student_id_visible": False})
    after_obs = _create_sample_observation({"student_id_visible": True})

    action = Action(op="select", target="applicant_type", value="Student")
    delta = StateDelta(revealed_fields=["student_id"])

    edge = graph.add_empirical_evidence(
        action=action,
        delta=delta,
        effect=TaxonomyEffect.REVEALS,
        target="student_id",
        before_obs=before_obs,
        after_obs=after_obs,
        step=1,
        run_id="RUN_001",
        evidence_level=1,
    )

    assert edge.edge_id in graph.edges
    assert edge.source == "applicant_type"
    assert edge.target == "student_id"
    assert edge.effect == TaxonomyEffect.REVEALS
    assert edge.status == EdgeStatus.CONFIRMED
    assert edge.observation_count == 1
    assert "applicant_type" in graph.vertices
    assert "student_id" in graph.vertices
    assert len(edge.evidence_history) == 1
    assert edge.evidence_history[0].evidence_level == 1
    assert edge.evidence_history[0].run_id == "RUN_001"
    assert edge.evidence_history[0].step == 1


def test_graph_rejects_unverified_hypothesis_as_confirmed():
    """Verifies that evidence with evidence_level < 1 is strictly rejected by ValueError."""
    graph = BehavioralGraph(form_id="F2_SCHOLARSHIP")
    before_obs = _create_sample_observation()
    after_obs = _create_sample_observation()
    action = Action(op="select", target="applicant_type", value="Student")
    delta = StateDelta(revealed_fields=["student_id"])

    with pytest.raises(ValueError, match="Invariant violation"):
        graph.add_empirical_evidence(
            action=action,
            delta=delta,
            effect=TaxonomyEffect.REVEALS,
            target="student_id",
            before_obs=before_obs,
            after_obs=after_obs,
            step=1,
            evidence_level=0,  # Semantic hypothesis level strictly forbidden
        )


def test_graph_preserves_provenance():
    """Verifies complete audit history of empirical evidence is preserved."""
    graph = BehavioralGraph(form_id="F2_SCHOLARSHIP")
    before_obs = _create_sample_observation({"student_id_visible": False})
    after_obs = _create_sample_observation({"student_id_visible": True})
    action = Action(op="select", target="applicant_type", value="Student")
    delta = StateDelta(revealed_fields=["student_id"], required_added=["student_id"])

    edge = graph.add_empirical_evidence(
        action=action,
        delta=delta,
        effect=TaxonomyEffect.REVEALS,
        target="student_id",
        before_obs=before_obs,
        after_obs=after_obs,
        step=3,
        run_id="PROVENANCE_RUN",
        evidence_level=1,
    )

    provenance = graph.get_provenance(edge.edge_id)
    assert len(provenance) == 1
    ev = provenance[0]
    assert ev.run_id == "PROVENANCE_RUN"
    assert ev.step == 3
    assert ev.evidence_source == "deterministic_browser_delta"
    assert ev.delta_summary["revealed"] == ["student_id"]
    assert ev.delta_summary["required_added"] == ["student_id"]
    assert len(ev.before_observation_hash) > 0
    assert len(ev.after_observation_hash) > 0
    assert ev.timestamp > 0.0


def test_graph_merges_repeated_evidence():
    """Verifies that multiple observations of the same transition merge into the edge history without duplication."""
    graph = BehavioralGraph(form_id="F2_SCHOLARSHIP", confirmation_threshold=2)
    before_obs = _create_sample_observation()
    after_obs = _create_sample_observation()
    action = Action(op="select", target="applicant_type", value="Student")
    delta = StateDelta(revealed_fields=["student_id"])

    edge1 = graph.add_empirical_evidence(
        action=action,
        delta=delta,
        effect=TaxonomyEffect.REVEALS,
        target="student_id",
        before_obs=before_obs,
        after_obs=after_obs,
        step=1,
        evidence_level=1,
    )
    assert edge1.status == EdgeStatus.OBSERVED
    assert edge1.observation_count == 1
    assert len(graph.edges) == 1

    edge2 = graph.add_empirical_evidence(
        action=action,
        delta=delta,
        effect=TaxonomyEffect.REVEALS,
        target="student_id",
        before_obs=before_obs,
        after_obs=after_obs,
        step=5,
        evidence_level=1,
    )
    assert edge2.edge_id == edge1.edge_id
    assert len(graph.edges) == 1
    assert edge2.status == EdgeStatus.CONFIRMED
    assert edge2.observation_count == 2
    assert edge2.first_observed_step == 1
    assert edge2.last_observed_step == 5
    assert len(edge2.evidence_history) == 2


def test_graph_records_conflicting_contexts():
    """Verifies that contradictory or null transitions transition the edge to CONFLICTED status."""
    graph = BehavioralGraph(form_id="F2_SCHOLARSHIP")
    before_obs = _create_sample_observation({"student_id_visible": False})
    after_obs = _create_sample_observation({"student_id_visible": True})
    action = Action(op="select", target="applicant_type", value="Student")
    delta = StateDelta(revealed_fields=["student_id"])

    edge = graph.add_empirical_evidence(
        action=action,
        delta=delta,
        effect=TaxonomyEffect.REVEALS,
        target="student_id",
        before_obs=before_obs,
        after_obs=after_obs,
        step=1,
        evidence_level=1,
    )
    assert edge.status == EdgeStatus.CONFIRMED

    # Now observe a contradictory transition where expected effect fails to occur
    graph.record_null_or_conflicting_transition(
        action=action,
        expected_effect=TaxonomyEffect.REVEALS,
        target="student_id",
        before_obs=before_obs,
        after_obs=before_obs,  # Unchanged
        step=2,
        run_id="CONFLICT_RUN",
    )

    assert edge.status == EdgeStatus.CONFLICTED
    assert edge in graph.get_conflicted_edges()
    assert len(edge.evidence_history) == 2
    assert "Expected REVEALS on student_id not observed" in str(edge.evidence_history[1].delta_summary)


def test_graph_serialization_is_deterministic(tmp_path):
    """Verifies that to_dict, to_json, from_json, and save_json round-trip faithfully and deterministically."""
    graph = BehavioralGraph(form_id="F2_SCHOLARSHIP", graph_version="1.0", confirmation_threshold=1)
    before_obs = _create_sample_observation()
    after_obs = _create_sample_observation()

    graph.add_empirical_evidence(
        action=Action(op="select", target="applicant_type", value="Student"),
        delta=StateDelta(revealed_fields=["student_id"]),
        effect=TaxonomyEffect.REVEALS,
        target="student_id",
        before_obs=before_obs,
        after_obs=after_obs,
        step=1,
        evidence_level=1,
    )
    graph.add_empirical_evidence(
        action=Action(op="select", target="citizenship", value="International"),
        delta=StateDelta(revealed_fields=["visa_type"]),
        effect=TaxonomyEffect.REVEALS,
        target="visa_type",
        before_obs=before_obs,
        after_obs=after_obs,
        step=2,
        evidence_level=1,
    )

    json_str_1 = graph.to_json()
    json_str_2 = graph.to_json()
    assert json_str_1 == json_str_2, "Graph JSON serialization must be deterministic"

    file_path = tmp_path / "behavioral_graph.json"
    graph.save_json(file_path)
    assert file_path.exists()

    with open(file_path, "r", encoding="utf-8") as f:
        loaded_json = f.read()

    restored_graph = BehavioralGraph.from_json(loaded_json)
    assert restored_graph.form_id == graph.form_id
    assert restored_graph.graph_version == graph.graph_version
    assert restored_graph.confirmation_threshold == graph.confirmation_threshold
    assert restored_graph.vertices == graph.vertices
    assert len(restored_graph.edges) == len(graph.edges)
    for eid, e in graph.edges.items():
        assert eid in restored_graph.edges
        assert restored_graph.edges[eid].source == e.source
        assert restored_graph.edges[eid].target == e.target
        assert restored_graph.edges[eid].effect == e.effect
        assert restored_graph.edges[eid].status == e.status


def test_graph_query_confirmed_edges():
    """Verifies querying confirmed edges returns only edges meeting the confirmation threshold."""
    graph = BehavioralGraph(form_id="F2_SCHOLARSHIP", confirmation_threshold=2)
    before_obs = _create_sample_observation()
    after_obs = _create_sample_observation()
    action = Action(op="select", target="applicant_type", value="Student")
    delta = StateDelta(revealed_fields=["student_id"])

    # Step 1: 1 observation < confirmation_threshold(2)
    graph.add_empirical_evidence(
        action=action,
        delta=delta,
        effect=TaxonomyEffect.REVEALS,
        target="student_id",
        before_obs=before_obs,
        after_obs=after_obs,
        step=1,
        evidence_level=1,
    )
    assert len(graph.get_confirmed_edges()) == 0

    # Step 2: 2 observations >= confirmation_threshold(2)
    graph.add_empirical_evidence(
        action=action,
        delta=delta,
        effect=TaxonomyEffect.REVEALS,
        target="student_id",
        before_obs=before_obs,
        after_obs=after_obs,
        step=2,
        evidence_level=1,
    )
    confirmed = graph.get_confirmed_edges()
    assert len(confirmed) == 1
    assert confirmed[0].source == "applicant_type"
    assert confirmed[0].target == "student_id"


def test_graph_query_conflicted_edges():
    """Verifies querying conflicted edges returns only conflicted edges."""
    graph = BehavioralGraph(form_id="F2_SCHOLARSHIP", confirmation_threshold=1)
    before_obs = _create_sample_observation()
    after_obs = _create_sample_observation()
    action1 = Action(op="select", target="applicant_type", value="Student")
    action2 = Action(op="select", target="citizenship", value="International")

    edge1 = graph.add_empirical_evidence(
        action=action1,
        delta=StateDelta(revealed_fields=["student_id"]),
        effect=TaxonomyEffect.REVEALS,
        target="student_id",
        before_obs=before_obs,
        after_obs=after_obs,
        step=1,
        evidence_level=1,
    )
    edge2 = graph.add_empirical_evidence(
        action=action2,
        delta=StateDelta(revealed_fields=["visa_type"]),
        effect=TaxonomyEffect.REVEALS,
        target="visa_type",
        before_obs=before_obs,
        after_obs=after_obs,
        step=2,
        evidence_level=1,
    )

    # Edge 1 is conflicted, Edge 2 is confirmed
    graph.record_null_or_conflicting_transition(
        action=action1,
        expected_effect=TaxonomyEffect.REVEALS,
        target="student_id",
        before_obs=before_obs,
        after_obs=before_obs,
        step=3,
    )

    conflicted = graph.get_conflicted_edges()
    assert len(conflicted) == 1
    assert conflicted[0].edge_id == edge1.edge_id

    confirmed = graph.get_confirmed_edges()
    assert len(confirmed) == 1
    assert confirmed[0].edge_id == edge2.edge_id


def test_ground_truth_never_accessed():
    """Verifies that BehavioralGraph module does not import or access ground truth benchmark metadata."""
    import asd_agent.graph.behavioral_graph as bg_mod
    import asd_agent.graph.models as gm_mod

    bg_source = open(bg_mod.__file__, "r", encoding="utf-8").read()
    gm_source = open(gm_mod.__file__, "r", encoding="utf-8").read()

    forbidden_tokens = ["ground_truth", "gold_graph", "hidden_rules", "secret_edges"]
    for token in forbidden_tokens:
        assert token not in bg_source, f"Forbidden token '{token}' found in behavioral_graph.py"
        assert token not in gm_source, f"Forbidden token '{token}' found in graph/models.py"


def test_edge_identity_includes_condition_and_action():
    """Verifies that edge identity is sensitive to condition value, action operation, effect, and context."""
    id1 = EmpiricalEdge.compute_edge_id(
        source="fieldA", condition_op="EQUALS", condition_val="1", action_op="select",
        effect=TaxonomyEffect.REVEALS, target="fieldB", context_fingerprint="CTX1"
    )
    # Different condition value
    id2 = EmpiricalEdge.compute_edge_id(
        source="fieldA", condition_op="EQUALS", condition_val="2", action_op="select",
        effect=TaxonomyEffect.REVEALS, target="fieldB", context_fingerprint="CTX1"
    )
    # Different action operation
    id3 = EmpiricalEdge.compute_edge_id(
        source="fieldA", condition_op="EQUALS", condition_val="1", action_op="type",
        effect=TaxonomyEffect.REVEALS, target="fieldB", context_fingerprint="CTX1"
    )
    # Different effect
    id4 = EmpiricalEdge.compute_edge_id(
        source="fieldA", condition_op="EQUALS", condition_val="1", action_op="select",
        effect=TaxonomyEffect.REQUIRES, target="fieldB", context_fingerprint="CTX1"
    )
    # Different context fingerprint
    id5 = EmpiricalEdge.compute_edge_id(
        source="fieldA", condition_op="EQUALS", condition_val="1", action_op="select",
        effect=TaxonomyEffect.REVEALS, target="fieldB", context_fingerprint="CTX2"
    )

    ids = {id1, id2, id3, id4, id5}
    assert len(ids) == 5, "All 5 computed edge IDs must be distinct"

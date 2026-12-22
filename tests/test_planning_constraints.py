"""
Unit Tests for Stage 10: Planning Constraint Translator & Context Matching
Tests translation of all taxonomy effects into formal planning constraints,
contextual compatibility checking, and filtering of invalid/non-factual edges.
"""

import pytest
from asd_agent.graph.models import EmpiricalEdge, EdgeStatus
from asd_agent.graph.behavioral_graph import BehavioralGraph
from asd_agent.state.models import FormObservation, FormFieldState, TaxonomyEffect
from asd_agent.planning.constraint_translator import (
    ConstraintTranslator,
    ConstraintType,
    PlanningConstraint,
)


def _create_obs(fields_dict=None):
    fields = {}
    if fields_dict:
        for fid, val in fields_dict.items():
            fields[fid] = FormFieldState(
                field_id=fid, tag="input", visible=True, enabled=True, value=val
            )
    return FormObservation(url="http://test.local", fields=fields)


def _create_edge(effect: TaxonomyEffect, source="src", cond="val", target="tgt", status=EdgeStatus.CONFIRMED, ctx=None):
    return EmpiricalEdge(
        edge_id="test_edge_001",
        source=source,
        condition_operator="EQUALS",
        condition_value=cond,
        action_op="select",
        effect=effect,
        target=target,
        context_fingerprint="CTX_01" if ctx else "GLOBAL",
        context_snapshot=ctx or {},
        status=status,
    )


def test_reveals_translation():
    """REVEALS translates to PRECONDITION_REVEAL."""
    edge = _create_edge(TaxonomyEffect.REVEALS, source="type", cond="Student", target="university")
    obs = _create_obs({"type": "Student"})
    c = ConstraintTranslator.translate_edge(edge, obs)

    assert c is not None
    assert c.constraint_type == ConstraintType.PRECONDITION_REVEAL
    assert c.is_applicable is True
    assert c.source_field == "type"
    assert c.target_field == "university"
    assert "reveal target 'university'" in c.semantic_rule.lower()


def test_requires_translation():
    """REQUIRES translates to REQUIREMENT_MANDATE."""
    edge = _create_edge(TaxonomyEffect.REQUIRES, source="type", cond="Student", target="student_id")
    obs = _create_obs()
    c = ConstraintTranslator.translate_edge(edge, obs)

    assert c is not None
    assert c.constraint_type == ConstraintType.REQUIREMENT_MANDATE
    assert c.target_field == "student_id"


def test_enables_translation():
    """ENABLES translates to PRECONDITION_ENABLE."""
    edge = _create_edge(TaxonomyEffect.ENABLES, source="agree_terms", cond="yes", target="submit_btn")
    obs = _create_obs()
    c = ConstraintTranslator.translate_edge(edge, obs)

    assert c is not None
    assert c.constraint_type == ConstraintType.PRECONDITION_ENABLE
    assert c.target_field == "submit_btn"


def test_disables_translation():
    """DISABLES translates to RESTRICTION_DISABLE."""
    edge = _create_edge(TaxonomyEffect.DISABLES, source="is_hazardous", cond="yes", target="ground_shipping")
    obs = _create_obs()
    c = ConstraintTranslator.translate_edge(edge, obs)

    assert c is not None
    assert c.constraint_type == ConstraintType.RESTRICTION_DISABLE
    assert c.target_field == "ground_shipping"


def test_changes_options_translation():
    """CHANGES_OPTIONS translates to REVALIDATE_OPTIONS."""
    edge = _create_edge(TaxonomyEffect.CHANGES_OPTIONS, source="region", cond="Non-EU", target="tariff")
    obs = _create_obs()
    c = ConstraintTranslator.translate_edge(edge, obs)

    assert c is not None
    assert c.constraint_type == ConstraintType.REVALIDATE_OPTIONS
    assert "revalidated against new options" in c.semantic_rule.lower()


def test_changes_validation_translation():
    """CHANGES_VALIDATION translates to REVALIDATE_VALIDATION."""
    edge = _create_edge(TaxonomyEffect.CHANGES_VALIDATION, source="loan_amount", cond="50000", target="guarantor")
    obs = _create_obs()
    c = ConstraintTranslator.translate_edge(edge, obs)

    assert c is not None
    assert c.constraint_type == ConstraintType.REVALIDATE_VALIDATION
    assert c.target_field == "guarantor"


def test_branches_workflow_translation():
    """BRANCHES_WORKFLOW translates to WORKFLOW_BRANCH."""
    edge = _create_edge(TaxonomyEffect.BRANCHES_WORKFLOW, source="tier", cond="enterprise", target="step_2")
    obs = _create_obs()
    c = ConstraintTranslator.translate_edge(edge, obs)

    assert c is not None
    assert c.constraint_type == ConstraintType.WORKFLOW_BRANCH


def test_mutates_value_translation():
    """MUTATES_VALUE translates to VALUE_MUTATION."""
    edge = _create_edge(TaxonomyEffect.MUTATES_VALUE, source="coupon", cond="SAVE50", target="discount_rate")
    obs = _create_obs()
    c = ConstraintTranslator.translate_edge(edge, obs)

    assert c is not None
    assert c.constraint_type == ConstraintType.VALUE_MUTATION


def test_context_match():
    """Verifies that an edge is applicable when context matches current observation."""
    ctx = {"applicant_type": "Student", "citizenship": "Domestic"}
    edge = _create_edge(TaxonomyEffect.REVEALS, source="program", cond="Honors", target="thesis_topic", ctx=ctx)

    # Observation with matching context
    obs = _create_obs({"applicant_type": "Student", "citizenship": "Domestic", "program": "Honors"})
    c = ConstraintTranslator.translate_edge(edge, obs)

    assert c is not None
    assert c.context_matches is True
    assert c.is_applicable is True
    assert c.status_label == "APPLICABLE"


def test_context_mismatch_does_not_apply_edge():
    """Verifies that an edge is marked EDGE_NOT_APPLICABLE when context diverges from current observation."""
    ctx = {"applicant_type": "Student"}
    edge = _create_edge(TaxonomyEffect.REVEALS, source="program", cond="Honors", target="thesis_topic", ctx=ctx)

    # Observation where applicant_type is Professional (conflicts with ctx)
    obs = _create_obs({"applicant_type": "Professional"})
    c = ConstraintTranslator.translate_edge(edge, obs)

    assert c is not None
    assert c.context_matches is False
    assert c.is_applicable is False
    assert c.status_label == "EDGE_NOT_APPLICABLE"

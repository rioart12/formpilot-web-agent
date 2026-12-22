"""
Unit Tests for Stage 10: Goal Tracker
Tests goal satisfaction, blocking, dynamic availability transitions,
and state-mutation/validation-induced goal invalidations.
"""

import pytest
from asd_agent.state.models import FormObservation, FormFieldState
from asd_agent.planning.goal_tracker import GoalTracker, GoalStatus


def test_goal_satisfied():
    """Verifies that a visible, enabled field matching target value is SATISFIED."""
    tracker = GoalTracker(user_profile={"applicant_type": "Student", "full_name": "Alice Smith"})
    obs = FormObservation(
        url="http://test.local/form",
        fields={
            "applicant_type": FormFieldState(
                field_id="applicant_type", tag="select", visible=True, enabled=True, value="Student"
            ),
            "full_name": FormFieldState(
                field_id="full_name", tag="input", visible=True, enabled=True, value="Alice Smith"
            ),
        },
    )

    statuses = tracker.update_goals(obs)
    assert statuses["applicant_type"].status == GoalStatus.SATISFIED
    assert statuses["full_name"].status == GoalStatus.SATISFIED
    assert tracker.is_all_satisfied() is True
    assert set(tracker.get_satisfied_goals()) == {"applicant_type", "full_name"}
    assert tracker.get_remaining_goals() == []


def test_goal_blocked():
    """Verifies that hidden or disabled fields are classified as BLOCKED."""
    tracker = GoalTracker(user_profile={"university_name": "MIT", "student_id": "12345"})
    obs = FormObservation(
        url="http://test.local/form",
        fields={
            "university_name": FormFieldState(
                field_id="university_name", tag="input", visible=False, enabled=True, value=""
            ),
            "student_id": FormFieldState(
                field_id="student_id", tag="input", visible=True, enabled=False, value=""
            ),
        },
    )

    statuses = tracker.update_goals(obs)
    assert statuses["university_name"].status == GoalStatus.BLOCKED
    assert statuses["student_id"].status == GoalStatus.BLOCKED
    assert tracker.is_all_satisfied() is False
    assert set(tracker.get_blocked_goals()) == {"university_name", "student_id"}


def test_goal_becomes_available():
    """Verifies that a previously hidden field transitions to AVAILABLE upon reveal."""
    tracker = GoalTracker(user_profile={"university_name": "MIT"})
    # Initial: hidden
    obs_initial = FormObservation(
        url="http://test.local/form",
        fields={
            "university_name": FormFieldState(
                field_id="university_name", tag="input", visible=False, enabled=True, value=""
            ),
        },
    )
    tracker.update_goals(obs_initial)
    assert tracker.get_status("university_name") == GoalStatus.BLOCKED

    # Revealed: visible and enabled, but empty value
    obs_revealed = FormObservation(
        url="http://test.local/form",
        fields={
            "university_name": FormFieldState(
                field_id="university_name", tag="input", visible=True, enabled=True, value=""
            ),
        },
    )
    tracker.update_goals(obs_revealed)
    assert tracker.get_status("university_name") == GoalStatus.AVAILABLE
    assert "university_name" in tracker.get_available_goals()


def test_goal_invalidation():
    """Verifies that a satisfied goal transitions to INVALIDATED if mutated or validation fails."""
    tracker = GoalTracker(user_profile={"loan_amount": "5000", "guarantor_name": "John Doe"})

    # Step 1: satisfied
    obs_satisfied = FormObservation(
        url="http://test.local/form",
        fields={
            "loan_amount": FormFieldState(
                field_id="loan_amount", tag="input", visible=True, enabled=True, value="5000"
            ),
            "guarantor_name": FormFieldState(
                field_id="guarantor_name", tag="input", visible=True, enabled=True, value="John Doe"
            ),
        },
    )
    tracker.update_goals(obs_satisfied)
    assert tracker.get_status("guarantor_name") == GoalStatus.SATISFIED

    # Step 2: Cross-validation invalidates guarantor_name
    obs_invalidated = FormObservation(
        url="http://test.local/form",
        fields={
            "loan_amount": FormFieldState(
                field_id="loan_amount", tag="input", visible=True, enabled=True, value="5000"
            ),
            "guarantor_name": FormFieldState(
                field_id="guarantor_name",
                tag="input",
                visible=True,
                enabled=True,
                value="John Doe",
                validation_message="Guarantor credentials require re-verification",
            ),
        },
    )
    tracker.update_goals(obs_invalidated)
    assert tracker.get_status("guarantor_name") == GoalStatus.INVALIDATED
    assert "guarantor_name" in tracker.get_invalidated_goals()
    assert "re-verification" in tracker.goals["guarantor_name"].invalidation_reason

    # Step 3: Value mutation also invalidates
    obs_mutated = FormObservation(
        url="http://test.local/form",
        fields={
            "loan_amount": FormFieldState(
                field_id="loan_amount", tag="input", visible=True, enabled=True, value="1000"
            ),
        },
    )
    tracker.update_goals(obs_mutated)
    assert tracker.get_status("loan_amount") == GoalStatus.INVALIDATED

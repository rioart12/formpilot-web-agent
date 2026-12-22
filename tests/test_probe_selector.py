"""
Unit Tests for Stage 8: Risk-Aware Active Probe Selector for ASD-Agent
Verifies safe selection, budget enforcement, determinism, risk/budget penalties,
ablation modes, redundancy penalties, and absence of ground-truth access.
"""

from pathlib import Path
import pytest
from playwright.async_api import async_playwright

from asd_agent.state.models import FormObservation, FormFieldState, Action, DependencyEdge, TaxonomyEffect
from asd_agent.probing.models import CandidateProbe, HypothesisGenerationResult
from asd_agent.probing.risk_estimator import RiskEstimator
from asd_agent.probing.candidate_generator import CandidateGenerator
from asd_agent.probing.probe_scorer import ProbeScorer, AblationMode
from asd_agent.probing.probe_selector import ProbeSelector, ProbeSelectionResult
from asd_agent.telemetry.run_logger import RunLogger, ExperimentMetadata
from asd_agent.observation.state_extractor import StateExtractor

FORMS_DIR = Path(__file__).parent.parent / "dynamic_form_bench" / "environments" / "forms"


@pytest.fixture
def f2_mock_observation() -> FormObservation:
    """Mock observation of F2 conditional scholarship initial state."""
    return FormObservation(
        url="http://test.local/f2",
        fields={
            "applicant_type": FormFieldState(
                field_id="applicant_type",
                tag="select",
                label="Applicant Type *",
                visible=True,
                enabled=True,
                required=True,
                value="",
                options=["", "Student", "Professional", "Other"],
                selector="#applicant_type",
            ),
            "full_name": FormFieldState(
                field_id="full_name",
                tag="input",
                label="Full Name *",
                visible=True,
                enabled=True,
                required=True,
                value="",
                selector="#full_name",
            ),
            "submit_btn": FormFieldState(
                field_id="submit_btn",
                tag="button",
                role="button",
                visible=True,
                enabled=True,
                selector="#submit_btn",
            ),
        },
    )


@pytest.fixture
def sample_hypotheses() -> HypothesisGenerationResult:
    return HypothesisGenerationResult(
        candidate_probes=[
            CandidateProbe(
                target_field_id="applicant_type",
                action_op="select",
                probe_value="Student",
                intended_effect=TaxonomyEffect.REVEALS,
                target_goal_field="university_name",
                semantic_relevance_prior=0.92,
                rationale="Selecting Student reveals university.",
                is_safe=True,
            ),
            CandidateProbe(
                target_field_id="applicant_type",
                action_op="select",
                probe_value="Professional",
                intended_effect=TaxonomyEffect.REVEALS,
                target_goal_field="company_name",
                semantic_relevance_prior=0.75,
                rationale="Selecting Professional reveals employer.",
                is_safe=True,
            ),
        ],
        hypothesized_edges=[
            DependencyEdge(
                source="applicant_type",
                condition_value="Student",
                effect=TaxonomyEffect.REVEALS,
                target="university_name",
                evidence_level=0,
                confidence=0.85,
            )
        ],
    )


# 1. test_selector_returns_only_safe_actions
def test_selector_returns_only_safe_actions(f2_mock_observation, sample_hypotheses):
    selector = ProbeSelector()
    res = selector.select_probe(
        observation=f2_mock_observation,
        user_profile={"applicant_type": "Student", "university_name": "MIT"},
        target_missing_fields=["university_name"],
        hypotheses=sample_hypotheses,
    )
    assert res is not None
    assert res.selected_action.op in ("select", "fill", "toggle")
    assert "submit" not in res.selected_action.op.lower()
    assert "submit" not in res.selected_action.target.lower()


# 2. test_selector_respects_action_budget
def test_selector_respects_action_budget(f2_mock_observation, sample_hypotheses):
    selector = ProbeSelector()
    res = selector.select_probe(
        observation=f2_mock_observation,
        user_profile={},
        target_missing_fields=["university_name"],
        hypotheses=sample_hypotheses,
        step_count=40,
        max_steps=40,
    )
    assert res is None


# 3. test_selector_respects_probe_budget
def test_selector_respects_probe_budget(f2_mock_observation, sample_hypotheses):
    selector = ProbeSelector()
    res = selector.select_probe(
        observation=f2_mock_observation,
        user_profile={},
        target_missing_fields=["university_name"],
        hypotheses=sample_hypotheses,
        probe_count=12,
        max_probes=12,
    )
    assert res is None


# 4. test_selector_deterministic_for_same_input
def test_selector_deterministic_for_same_input(f2_mock_observation, sample_hypotheses):
    selector = ProbeSelector()
    res1 = selector.select_probe(
        observation=f2_mock_observation,
        user_profile={"applicant_type": "Student", "university_name": "MIT"},
        target_missing_fields=["university_name"],
        hypotheses=sample_hypotheses,
    )
    # Re-initialize selector to reset probed history
    selector2 = ProbeSelector()
    res2 = selector2.select_probe(
        observation=f2_mock_observation,
        user_profile={"applicant_type": "Student", "university_name": "MIT"},
        target_missing_fields=["university_name"],
        hypotheses=sample_hypotheses,
    )
    assert res1 is not None and res2 is not None
    assert res1.selected_action.target == res2.selected_action.target
    assert res1.selected_action.value == res2.selected_action.value
    assert res1.score == res2.score


# 5. test_high_risk_action_is_never_selected_as_probe
def test_high_risk_action_is_never_selected_as_probe(f2_mock_observation):
    malicious_hypotheses = HypothesisGenerationResult(
        candidate_probes=[
            CandidateProbe(
                target_field_id="submit_btn",
                action_op="click",
                probe_value="",
                intended_effect=TaxonomyEffect.REVEALS,
                target_goal_field="secret",
                semantic_relevance_prior=1.0,  # Maximum semantic prior!
                is_safe=False,
            )
        ]
    )
    selector = ProbeSelector()
    res = selector.select_probe(
        observation=f2_mock_observation,
        user_profile={},
        target_missing_fields=["secret"],
        hypotheses=malicious_hypotheses,
    )
    assert res is not None
    # Must NOT select submit_btn despite 1.0 prior
    assert res.selected_action.target != "submit_btn"
    assert res.components.risk <= 0.35


# 6. test_semantic_hypothesis_used_as_prior_only
def test_semantic_hypothesis_used_as_prior_only(f2_mock_observation, sample_hypotheses):
    selector = ProbeSelector()
    res = selector.select_probe(
        observation=f2_mock_observation,
        user_profile={"applicant_type": "Student", "university_name": "MIT"},
        target_missing_fields=["university_name"],
        hypotheses=sample_hypotheses,
    )
    assert res is not None
    # Crucial scientific check: Selector does not alter hypothesis evidence_level
    for h in sample_hypotheses.hypothesized_edges:
        assert h.evidence_level == 0


# 7. test_ground_truth_not_accessed
def test_ground_truth_not_accessed(f2_mock_observation, sample_hypotheses):
    selector = ProbeSelector()
    res = selector.select_probe(
        observation=f2_mock_observation,
        user_profile={},
        target_missing_fields=["university_name"],
        hypotheses=sample_hypotheses,
    )
    assert res is not None
    assert res.ground_truth_accessed is False


# 8. test_risk_penalty_changes_selection
def test_risk_penalty_changes_selection(f2_mock_observation):
    """Verifies that higher risk penalty shifts selection from higher-risk to lower-risk candidates."""
    # S3 ignores risk, while S4 penalizes risk
    scorer_s3 = ProbeScorer(lambda_risk=0.0)
    scorer_s4 = ProbeScorer(lambda_risk=2.0)

    # Low risk action (dropdown) vs medium risk action (navigation)
    low_risk = Action(op="select", target="applicant_type", value="Student")
    med_risk = Action(op="click", target="next_step", value="")

    obs = FormObservation(
        url="http://test.local",
        fields={
            "applicant_type": FormFieldState(field_id="applicant_type", tag="select", visible=True, enabled=True, options=["Student"]),
            "next_step": FormFieldState(field_id="next_step", tag="button", visible=True, enabled=True),
        }
    )

    s3_low = scorer_s3.score_candidate(low_risk, obs, {}, [], mode=AblationMode.S3_INFO_GAIN_ONLY)
    s4_low = scorer_s4.score_candidate(low_risk, obs, {}, [], mode=AblationMode.S4_INFO_GAIN_RISK)

    s3_med = scorer_s3.score_candidate(med_risk, obs, {}, [], mode=AblationMode.S3_INFO_GAIN_ONLY)
    s4_med = scorer_s4.score_candidate(med_risk, obs, {}, [], mode=AblationMode.S4_INFO_GAIN_RISK)

    # Risk penalty significantly degrades med_risk score in S4
    assert s4_med.score < s3_med.score


# 9. test_budget_penalty_changes_selection
def test_budget_penalty_changes_selection(f2_mock_observation, sample_hypotheses):
    """Verifies that as step_count approaches max_steps, budget penalty increases."""
    selector = ProbeSelector()
    res_early = selector.select_probe(
        observation=f2_mock_observation,
        user_profile={"applicant_type": "Student"},
        target_missing_fields=["university_name"],
        hypotheses=sample_hypotheses,
        step_count=2,
        probe_count=1,
    )

    selector_late = ProbeSelector()
    res_late = selector_late.select_probe(
        observation=f2_mock_observation,
        user_profile={"applicant_type": "Student"},
        target_missing_fields=["university_name"],
        hypotheses=sample_hypotheses,
        step_count=35,
        probe_count=10,
    )

    assert res_early is not None and res_late is not None
    assert res_late.components.budget_penalty > res_early.components.budget_penalty
    assert res_late.score < res_early.score


# 10. test_redundant_probe_penalty
def test_redundant_probe_penalty(f2_mock_observation, sample_hypotheses):
    """Verifies that executing a probe applies a redundancy penalty on repeated selection."""
    selector = ProbeSelector()
    res1 = selector.select_probe(
        observation=f2_mock_observation,
        user_profile={"applicant_type": "Student"},
        target_missing_fields=["university_name"],
        hypotheses=sample_hypotheses,
    )
    assert res1 is not None
    assert res1.selected_action.target == "applicant_type"
    assert res1.selected_action.value == "Student"

    # Second selection: (applicant_type, Student) is now in probed_history
    res2 = selector.select_probe(
        observation=f2_mock_observation,
        user_profile={"applicant_type": "Student"},
        target_missing_fields=["university_name"],
        hypotheses=sample_hypotheses,
    )
    assert res2 is not None
    # Selector should choose a non-redundant alternative (e.g. Professional or Other)
    assert res2.selected_action.value != "Student"


# 11. test_empty_hypothesis_set
def test_empty_hypothesis_set(f2_mock_observation):
    """Verifies that selector gracefully operates without LLM hypotheses using deterministic candidates."""
    selector = ProbeSelector()
    res = selector.select_probe(
        observation=f2_mock_observation,
        user_profile={"applicant_type": "Student"},
        target_missing_fields=["university_name"],
        hypotheses=None,
    )
    assert res is not None
    assert res.hypothesis_source == "none"
    assert res.selected_action.target == "applicant_type"


# 12. test_empty_candidate_set
def test_empty_candidate_set():
    """Verifies that when observation has no interactive fields, returns None without error."""
    empty_obs = FormObservation(url="http://test.local", fields={})
    selector = ProbeSelector()
    res = selector.select_probe(
        observation=empty_obs,
        user_profile={},
        target_missing_fields=[],
    )
    assert res is None


# 13. test_malformed_hypothesis_handling
def test_malformed_hypothesis_handling(f2_mock_observation):
    """Verifies resilience to malformed hypothesis objects."""
    malformed_hypotheses = HypothesisGenerationResult(
        candidate_probes=[],
        hypothesized_edges=[],
        raw_llm_response="MALFORMED_GARBAGE",
    )
    selector = ProbeSelector()
    res = selector.select_probe(
        observation=f2_mock_observation,
        user_profile={},
        target_missing_fields=[],
        hypotheses=malformed_hypotheses,
    )
    assert res is not None  # Falls back to deterministic candidates seamlessly


# 14. test_selector_logs_components
def test_selector_logs_components(f2_mock_observation, sample_hypotheses):
    """Verifies that structured run logger records probe selection events."""
    meta = ExperimentMetadata(
        run_id="PROBE_LOG_TEST",
        agent_name="ASD_STAGE8",
        form_id="F2",
        task_id="T01",
    )
    logger = RunLogger(metadata=meta)
    selector = ProbeSelector(logger=logger)

    res = selector.select_probe(
        observation=f2_mock_observation,
        user_profile={"applicant_type": "Student"},
        target_missing_fields=["university_name"],
        hypotheses=sample_hypotheses,
        step_count=3,
        probe_count=1,
    )
    assert res is not None
    assert len(logger.events) >= 1
    event = logger.events[-1]
    assert event["event"] == "probe_selection"
    assert "components" in event
    assert event["components"]["semantic_relevance"] > 0.0


# 23. Small Integration Verification on F1, F2, F4, F6
@pytest.mark.asyncio
async def test_small_integration_on_all_foundational_forms():
    """Integration check: Runs ProbeSelector on all 4 benchmark forms with Playwright observations."""
    form_files = {
        "F1": "f1_static_job_app.html",
        "F2": "f2_conditional_scholarship.html",
        "F4": "f4_multihop_customs.html",
        "F6": "f6_cross_validation_loan.html",
    }

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)

        for fid, fname in form_files.items():
            page = await browser.new_page()
            form_path = (FORMS_DIR / fname).resolve().as_uri()
            await page.goto(form_path)

            obs = await StateExtractor.extract_observation(page)
            selector = ProbeSelector()

            result = selector.select_probe(
                observation=obs,
                user_profile={"applicant_type": "Student", "monthly_income": "2000"},
                target_missing_fields=["university_name", "guarantor_name"],
            )

            assert result is not None, f"ProbeSelector should find candidates for {fid}"
            assert result.selected_action.op in ("select", "fill", "toggle", "click")
            assert "submit" not in result.selected_action.target.lower()
            assert result.components.risk <= 0.35, f"Selected probe must be safe on {fid}"
            assert result.ground_truth_accessed is False

            await page.close()

        await browser.close()

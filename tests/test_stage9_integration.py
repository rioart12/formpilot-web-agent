"""
Integration Tests for Stage 9: Empirical Learned Behavioral Graph
Verifies end-to-end integration across foundational forms (F2, F4, F6):
browser interaction -> stabilization -> state delta -> rule-based effect inference
-> empirical evidence ingestion -> confirmed behavioral graph.
Also strictly tests that semantic hypotheses cannot bypass empirical verification.
"""

from pathlib import Path
import pytest
from playwright.async_api import async_playwright

from asd_agent.graph.models import EdgeStatus, EmpiricalEdge
from asd_agent.graph.behavioral_graph import BehavioralGraph
from asd_agent.state.models import Action, TaxonomyEffect, StateDelta
from asd_agent.observation.state_extractor import StateExtractor
from asd_agent.observation.stabilization import StateStabilizer
from asd_agent.state.state_delta import StateDeltaEngine
from asd_agent.effects.effect_inferer import RuleBasedEffectInferer
from asd_agent.probing.hypothesis_generator import SemanticHypothesisGenerator
from asd_agent.probing.models import HypothesisGenerationRequest
from asd_agent.probing.llm_provider import MockLLMProvider

FORMS_DIR = Path(__file__).parent.parent / "dynamic_form_bench" / "environments" / "forms"


@pytest.mark.asyncio
async def test_f2_probe_creates_empirical_reveal_edge():
    """F2 scholarship form: probe selecting 'Student' reveals 'university_name' and 'student_id'."""
    form_path = (FORMS_DIR / "f2_conditional_scholarship.html").resolve().as_uri()
    stabilizer = StateStabilizer()
    graph = BehavioralGraph(form_id="F2_SCHOLARSHIP", confirmation_threshold=1)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(form_path)

        obs_before = await StateExtractor.extract_observation(page)
        probe_action = Action(op="select", target="applicant_type", value="Student")

        await page.select_option("#applicant_type", probe_action.value)
        obs_after = await stabilizer.wait_for_stabilization(page)
        await browser.close()

    delta = StateDeltaEngine.compute_delta(obs_before, obs_after)
    inferred_edges = RuleBasedEffectInferer.infer_effects(probe_action, delta)

    for edge_def in inferred_edges:
        graph.add_empirical_evidence(
            action=probe_action,
            delta=delta,
            effect=edge_def.effect,
            target=edge_def.target,
            before_obs=obs_before,
            after_obs=obs_after,
            step=1,
            run_id="INTEG_F2_RUN",
            evidence_level=1,
        )

    # Verify reveals edge on student_id
    edges_for_action = graph.get_edges_for_action(probe_action)
    reveal_targets = {e.target for e in edges_for_action if e.effect == TaxonomyEffect.REVEALS}
    assert "student_id" in reveal_targets
    assert "university_name" in reveal_targets

    confirmed = graph.get_confirmed_edges()
    assert len(confirmed) >= 2
    for ce in confirmed:
        assert ce.status == EdgeStatus.CONFIRMED
        assert ce.evidence_history[0].evidence_level == 1
        assert ce.evidence_history[0].evidence_source == "deterministic_browser_delta"


@pytest.mark.asyncio
async def test_f2_requiredness_change_creates_empirical_edge():
    """F2 scholarship form: probe selecting 'Student' makes 'student_id' required."""
    form_path = (FORMS_DIR / "f2_conditional_scholarship.html").resolve().as_uri()
    stabilizer = StateStabilizer()
    graph = BehavioralGraph(form_id="F2_SCHOLARSHIP", confirmation_threshold=1)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(form_path)

        obs_before = await StateExtractor.extract_observation(page)
        probe_action = Action(op="select", target="applicant_type", value="Student")

        await page.select_option("#applicant_type", probe_action.value)
        obs_after = await stabilizer.wait_for_stabilization(page)
        await browser.close()

    delta = StateDeltaEngine.compute_delta(obs_before, obs_after)
    inferred_edges = RuleBasedEffectInferer.infer_effects(probe_action, delta)

    for edge_def in inferred_edges:
        graph.add_empirical_evidence(
            action=probe_action,
            delta=delta,
            effect=edge_def.effect,
            target=edge_def.target,
            before_obs=obs_before,
            after_obs=obs_after,
            step=1,
            run_id="INTEG_F2_REQ_RUN",
            evidence_level=1,
        )

    requires_edges = [
        e for e in graph.get_edges_for_action(probe_action)
        if e.effect == TaxonomyEffect.REQUIRES
    ]
    requires_targets = {e.target for e in requires_edges}
    assert "student_id" in requires_targets
    assert "university_name" in requires_targets
    for e in requires_edges:
        assert e.status == EdgeStatus.CONFIRMED


@pytest.mark.asyncio
async def test_f4_multihop_creates_distinct_edges():
    """F4 customs form: multi-hop probe sequence creates distinct empirical edges in the graph."""
    form_path = (FORMS_DIR / "f4_multihop_customs.html").resolve().as_uri()
    stabilizer = StateStabilizer()
    graph = BehavioralGraph(form_id="F4_CUSTOMS", confirmation_threshold=1)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(form_path)

        # Hop 1: declaration_type -> Commercial
        obs_0 = await StateExtractor.extract_observation(page)
        hop1_action = Action(op="select", target="declaration_type", value="Commercial")
        await page.select_option("#declaration_type", "Commercial")
        obs_1 = await stabilizer.wait_for_stabilization(page)

        delta_1 = StateDeltaEngine.compute_delta(obs_0, obs_1)
        edges_1 = RuleBasedEffectInferer.infer_effects(hop1_action, delta_1)
        for ed in edges_1:
            graph.add_empirical_evidence(
                action=hop1_action,
                delta=delta_1,
                effect=ed.effect,
                target=ed.target,
                before_obs=obs_0,
                after_obs=obs_1,
                step=1,
                run_id="INTEG_F4_MULTIHOP",
                evidence_level=1,
            )

        # Hop 2: export_region -> Non-EU
        hop2_action = Action(op="select", target="export_region", value="Non-EU")
        await page.select_option("#export_region", "Non-EU")
        obs_2 = await stabilizer.wait_for_stabilization(page)

        delta_2 = StateDeltaEngine.compute_delta(obs_1, obs_2)
        edges_2 = RuleBasedEffectInferer.infer_effects(hop2_action, delta_2)
        for ed in edges_2:
            graph.add_empirical_evidence(
                action=hop2_action,
                delta=delta_2,
                effect=ed.effect,
                target=ed.target,
                before_obs=obs_1,
                after_obs=obs_2,
                step=2,
                run_id="INTEG_F4_MULTIHOP",
                evidence_level=1,
            )

        await browser.close()

    # Hop 1 revealed export_region
    hop1_edges = graph.get_edges_for_action(hop1_action)
    assert any(e.target == "export_region" and e.effect == TaxonomyEffect.REVEALS for e in hop1_edges)

    # Hop 2 revealed customs_broker_id and tariff_category
    hop2_edges = graph.get_edges_for_action(hop2_action)
    hop2_targets = {e.target for e in hop2_edges if e.effect == TaxonomyEffect.REVEALS}
    assert "customs_broker_id" in hop2_targets
    assert "tariff_category" in hop2_targets

    # Graph contains distinct vertices across both hops
    assert "declaration_type" in graph.vertices
    assert "export_region" in graph.vertices
    assert "customs_broker_id" in graph.vertices
    assert "tariff_category" in graph.vertices


@pytest.mark.asyncio
async def test_f6_validation_effect_is_recorded():
    """F6 loan form: debt-to-income mismatch triggers validation alert and required guarantor."""
    form_path = (FORMS_DIR / "f6_cross_validation_loan.html").resolve().as_uri()
    stabilizer = StateStabilizer()
    graph = BehavioralGraph(form_id="F6_LOAN", confirmation_threshold=1)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(form_path)

        # Baseline: enter monthly income
        await page.fill("#monthly_income", "1000")
        await stabilizer.wait_for_stabilization(page)
        obs_before = await StateExtractor.extract_observation(page)

        # Action: enter high loan amount exceeding 5x monthly income
        loan_action = Action(op="type", target="loan_amount", value="10000")
        await page.fill("#loan_amount", "10000")
        # F6 has a 250ms debounce timer; wait for stabilization
        obs_after = await stabilizer.wait_for_stabilization(page)
        await browser.close()

    delta = StateDeltaEngine.compute_delta(obs_before, obs_after)
    edges = RuleBasedEffectInferer.infer_effects(loan_action, delta)

    for ed in edges:
        graph.add_empirical_evidence(
            action=loan_action,
            delta=delta,
            effect=ed.effect,
            target=ed.target,
            before_obs=obs_before,
            after_obs=obs_after,
            step=1,
            run_id="INTEG_F6_RUN",
            evidence_level=1,
        )

    # Should have recorded REQUIRES on guarantor_name or CHANGES_VALIDATION
    loan_edges = graph.get_edges_for_action(loan_action)
    effects = {(e.effect, e.target) for e in loan_edges}
    assert (TaxonomyEffect.REQUIRES, "guarantor_name") in effects or (TaxonomyEffect.CHANGES_VALIDATION, "alert_banner") in effects


@pytest.mark.asyncio
async def test_llm_hypothesis_does_not_bypass_empirical_verification():
    """Strict separation invariant: Semantic hypotheses cannot enter the graph without empirical browser delta."""
    form_path = (FORMS_DIR / "f2_conditional_scholarship.html").resolve().as_uri()
    stabilizer = StateStabilizer()
    graph = BehavioralGraph(form_id="F2_SCHOLARSHIP", confirmation_threshold=1)

    # 1. Generate semantic hypotheses via Stage 5 LLM Generator
    provider = MockLLMProvider()
    generator = SemanticHypothesisGenerator(llm_provider=provider)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(form_path)
        obs_initial = await StateExtractor.extract_observation(page)

        request = HypothesisGenerationRequest(
            observation=obs_initial,
            user_profile={"applicant_type": "Student", "student_id": "ST12345"},
            target_missing_fields=["student_id"],
        )
        hypo_result = await generator.generate_hypotheses(request)

        assert len(hypo_result.hypothesized_edges) > 0
        first_hyp = hypo_result.hypothesized_edges[0]
        # Invariant check from Stage 5
        assert first_hyp.evidence_level == 0

        # Attempt to insert unverified hypothesis directly into empirical graph must fail
        dummy_delta = StateDelta()
        with pytest.raises(ValueError, match="Invariant violation"):
            graph.add_empirical_evidence(
                action=Action(op="select", target=first_hyp.source, value=first_hyp.condition_value),
                delta=dummy_delta,
                effect=first_hyp.effect,
                target=first_hyp.target,
                before_obs=obs_initial,
                after_obs=obs_initial,
                step=0,
                evidence_level=first_hyp.evidence_level,  # 0!
            )

        # Graph remains completely empty
        assert len(graph.edges) == 0

        # 2. Only after empirical browser execution can the transition be admitted
        probe_action = Action(op="select", target="applicant_type", value="Student")
        await page.select_option("#applicant_type", probe_action.value)
        obs_after = await stabilizer.wait_for_stabilization(page)
        await browser.close()

    real_delta = StateDeltaEngine.compute_delta(obs_initial, obs_after)
    real_edges = RuleBasedEffectInferer.infer_effects(probe_action, real_delta)

    for re in real_edges:
        graph.add_empirical_evidence(
            action=probe_action,
            delta=real_delta,
            effect=re.effect,
            target=re.target,
            before_obs=obs_initial,
            after_obs=obs_after,
            step=1,
            evidence_level=re.evidence_level,  # 1!
        )

    # Now graph contains confirmed empirical edges
    assert len(graph.edges) > 0
    assert len(graph.get_confirmed_edges()) > 0

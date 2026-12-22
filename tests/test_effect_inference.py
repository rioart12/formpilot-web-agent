"""
Test Rule-Based Effect Inference Engine (Stage 4)
Verifies that detected state deltas are correctly mapped to formal TaxonomyEffect DependencyEdges.
"""

from pathlib import Path
import pytest
from playwright.async_api import async_playwright

from asd_agent.state.models import Action, TaxonomyEffect, StateDelta
from asd_agent.observation.state_extractor import StateExtractor
from asd_agent.observation.stabilization import StateStabilizer
from asd_agent.state.state_delta import StateDeltaEngine
from asd_agent.effects.effect_inferer import RuleBasedEffectInferer

FORMS_DIR = Path(__file__).parent.parent / "dynamic_form_bench" / "environments" / "forms"


def test_unit_effect_inference():
    """Unit test checking mapping from artificial StateDelta to DependencyEdges."""
    action = Action(op="select", target="applicant_type", value="Student")
    delta = StateDelta(
        revealed_fields=["university_name", "student_id"],
        required_added=["student_id"],
    )

    edges = RuleBasedEffectInferer.infer_effects(action, delta)
    assert len(edges) == 3

    edge_types = {(e.effect, e.target) for e in edges}
    assert (TaxonomyEffect.REVEALS, "university_name") in edge_types
    assert (TaxonomyEffect.REVEALS, "student_id") in edge_types
    assert (TaxonomyEffect.REQUIRES, "student_id") in edge_types

    for e in edges:
        assert e.source == "applicant_type"
        assert e.condition_value == "Student"
        assert e.confidence == 1.0
        assert e.evidence_level == 1


@pytest.mark.asyncio
async def test_end_to_end_effect_discovery_f2():
    """End-to-end integration: Playwright interaction -> Stabilization -> Delta -> Inferred Edges."""
    form_path = (FORMS_DIR / "f2_conditional_scholarship.html").resolve().as_uri()
    stabilizer = StateStabilizer()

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
    edges = RuleBasedEffectInferer.infer_effects(probe_action, delta)

    targets_revealed = [e.target for e in edges if e.effect == TaxonomyEffect.REVEALS]
    targets_required = [e.target for e in edges if e.effect == TaxonomyEffect.REQUIRES]

    assert "university_name" in targets_revealed
    assert "student_id" in targets_revealed
    assert "student_id" in targets_required

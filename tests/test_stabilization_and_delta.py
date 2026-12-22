"""
Test Stabilization Protocol and State Delta Engine (Stage 3)
Verifies that StateStabilizer handles async debounces and StateDeltaEngine isolates semantic mutations.
"""

from pathlib import Path
import pytest
from playwright.async_api import async_playwright

from asd_agent.observation.state_extractor import StateExtractor
from asd_agent.observation.stabilization import StateStabilizer
from asd_agent.state.state_delta import StateDeltaEngine

FORMS_DIR = Path(__file__).parent.parent / "dynamic_form_bench" / "environments" / "forms"


@pytest.mark.asyncio
async def test_f1_negative_control_zero_structural_delta():
    """Typing into an independent field must produce zero structural state changes."""
    form_path = (FORMS_DIR / "f1_static_job_app.html").resolve().as_uri()

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(form_path)

        obs_before = await StateExtractor.extract_observation(page)
        await page.fill("#full_name", "Jane Doe")
        obs_after = await StateExtractor.extract_observation(page)

        await browser.close()

    delta = StateDeltaEngine.compute_delta(obs_before, obs_after)
    assert len(delta.revealed_fields) == 0
    assert len(delta.hidden_fields) == 0
    assert len(delta.required_added) == 0
    assert len(delta.required_removed) == 0
    assert len(delta.disabled_fields) == 0
    assert len(delta.alerts_added) == 0


@pytest.mark.asyncio
async def test_f2_conditional_reveal_delta():
    """Selecting 'Student' must reveal university_name and student_id, and make them required."""
    form_path = (FORMS_DIR / "f2_conditional_scholarship.html").resolve().as_uri()
    stabilizer = StateStabilizer()

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(form_path)

        obs_before = await StateExtractor.extract_observation(page)
        await page.select_option("#applicant_type", "Student")
        obs_after = await stabilizer.wait_for_stabilization(page)

        # Transition to Professional
        await page.select_option("#applicant_type", "Professional")
        obs_prof = await stabilizer.wait_for_stabilization(page)

        await browser.close()

    delta1 = StateDeltaEngine.compute_delta(obs_before, obs_after)
    assert "university_name" in delta1.revealed_fields
    assert "student_id" in delta1.revealed_fields
    assert "student_id" in delta1.required_added
    assert "company_name" not in delta1.revealed_fields

    delta2 = StateDeltaEngine.compute_delta(obs_after, obs_prof)
    assert "university_name" in delta2.hidden_fields
    assert "student_id" in delta2.hidden_fields
    assert "company_name" in delta2.revealed_fields
    assert "job_title" in delta2.revealed_fields
    assert "company_name" in delta2.required_added
    assert "student_id" in delta2.required_removed


@pytest.mark.asyncio
async def test_f4_multihop_cascade_and_cross_field_disable():
    """Verifies 2-hop cascade Commercial -> Non-EU -> Broker, plus hazmat cross-field disablement."""
    form_path = (FORMS_DIR / "f4_multihop_customs.html").resolve().as_uri()
    stabilizer = StateStabilizer()

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(form_path)

        obs_start = await StateExtractor.extract_observation(page)

        # Hop 1: Select Commercial
        await page.select_option("#declaration_type", "Commercial")
        obs_hop1 = await stabilizer.wait_for_stabilization(page)
        delta1 = StateDeltaEngine.compute_delta(obs_start, obs_hop1)
        assert "export_region" in delta1.revealed_fields
        assert "customs_broker_id" not in delta1.revealed_fields

        # Hop 2: Select Non-EU
        await page.select_option("#export_region", "Non-EU")
        obs_hop2 = await stabilizer.wait_for_stabilization(page)
        delta2 = StateDeltaEngine.compute_delta(obs_hop1, obs_hop2)
        assert "customs_broker_id" in delta2.revealed_fields
        assert "tariff_category" in delta2.revealed_fields

        # Cross-field: Check Hazardous Materials
        await page.check("#is_hazardous")
        obs_hazmat = await stabilizer.wait_for_stabilization(page)
        delta3 = StateDeltaEngine.compute_delta(obs_hop2, obs_hazmat)
        assert "hazmat_cert_id" in delta3.revealed_fields
        assert "hazmat_cert_id" in delta3.required_added
        # Disabling opt_standard mutates the selectable options domain of shipping_mode (CHANGES_OPTIONS)
        assert any(
            fid == "shipping_mode" and "STANDARD" in old_opts and "STANDARD" not in new_opts
            for fid, old_opts, new_opts in delta3.options_mutated
        )

        await browser.close()


@pytest.mark.asyncio
async def test_f6_debounced_cross_validation_stabilization():
    """Verifies that StateStabilizer correctly waits for asynchronous 250ms debounced loan check."""
    form_path = (FORMS_DIR / "f6_cross_validation_loan.html").resolve().as_uri()
    stabilizer = StateStabilizer()

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(form_path)

        obs_start = await StateExtractor.extract_observation(page)

        # Fill income = 1000 and loan = 10000 (> 5x threshold)
        await page.fill("#monthly_income", "1000")
        await page.fill("#loan_amount", "10000")

        # Must stabilize after debounce
        obs_stable = await stabilizer.wait_for_stabilization(page)

        await browser.close()

    delta = StateDeltaEngine.compute_delta(obs_start, obs_stable)
    assert "guarantor_name" in delta.required_added
    assert len(delta.alerts_added) > 0
    assert any("High Debt-to-Income" in alert for alert in delta.alerts_added)

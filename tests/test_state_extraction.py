"""
Test State Extraction on Foundational Benchmark Forms (Stage 2)
Verifies that StateExtractor correctly identifies fields, visibility, requiredness, and options.
"""

from pathlib import Path
import pytest
from playwright.async_api import async_playwright

from asd_agent.observation.state_extractor import StateExtractor

FORMS_DIR = Path(__file__).parent.parent / "dynamic_form_bench" / "environments" / "forms"


@pytest.mark.asyncio
async def test_f1_static_form_extraction():
    form_path = (FORMS_DIR / "f1_static_job_app.html").resolve().as_uri()
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(form_path)

        obs = await StateExtractor.extract_observation(page)
        await browser.close()

    assert "full_name" in obs.fields
    assert obs.fields["full_name"].visible is True
    assert obs.fields["full_name"].required is True

    assert "email" in obs.fields
    assert obs.fields["email"].required is True

    assert "phone" in obs.fields
    assert obs.fields["phone"].required is False

    assert "years_experience" in obs.fields
    assert obs.fields["years_experience"].required is True
    assert "0-1" in obs.fields["years_experience"].options
    assert "2-4" in obs.fields["years_experience"].options

    assert "portfolio_url" in obs.fields
    assert obs.fields["portfolio_url"].required is False


@pytest.mark.asyncio
async def test_f2_initial_conditional_visibility():
    form_path = (FORMS_DIR / "f2_conditional_scholarship.html").resolve().as_uri()

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(form_path)

        obs = await StateExtractor.extract_observation(page)
        await browser.close()

    assert "applicant_type" in obs.fields
    assert obs.fields["applicant_type"].visible is True

    # In initial state, conditional fields must be NOT visible
    assert "university_name" in obs.fields
    assert obs.fields["university_name"].visible is False
    assert obs.fields["student_id"].visible is False
    assert obs.fields["company_name"].visible is False
    assert obs.fields["job_title"].visible is False


@pytest.mark.asyncio
async def test_f4_initial_multihop_visibility():
    form_path = (FORMS_DIR / "f4_multihop_customs.html").resolve().as_uri()

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(form_path)

        obs = await StateExtractor.extract_observation(page)
        await browser.close()

    assert obs.fields["declaration_type"].visible is True
    assert obs.fields["export_region"].visible is False
    assert obs.fields["customs_broker_id"].visible is False
    assert obs.fields["tariff_category"].visible is False
    assert obs.fields["hazmat_cert_id"].visible is False


@pytest.mark.asyncio
async def test_f6_initial_cross_validation_state():
    form_path = (FORMS_DIR / "f6_cross_validation_loan.html").resolve().as_uri()

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(form_path)

        obs = await StateExtractor.extract_observation(page)
        await browser.close()

    assert obs.fields["monthly_income"].visible is True
    assert obs.fields["loan_amount"].visible is True
    assert obs.fields["guarantor_name"].visible is True
    assert obs.fields["guarantor_name"].required is False
    assert len(obs.active_alerts) == 0

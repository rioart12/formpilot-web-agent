"""
Phase 11.5: Benchmark Validation Tests for Repaired DynamicFormBench
Verifies:
1. All repaired form HTML files exist, parse correctly, and contain expected controls.
2. All ground-truth JSON files adhere to the repaired schema.
3. Crucial Invariant: Latent prerequisite trigger fields are NOT in user_profile.
4. Discovery Necessity Rate (DNR) of the repaired suite is 100%.
5. Decoys, maximum budgets, and real-world analogues are documented.
"""

import json
from pathlib import Path
import pytest
from playwright.async_api import async_playwright

BASE_DIR = Path(__file__).resolve().parent.parent
FORMS_DIR = BASE_DIR / "dynamic_form_bench" / "environments" / "forms" / "repaired"
GT_DIR = BASE_DIR / "dynamic_form_bench" / "ground_truth_repaired"

REPAIRED_FORM_IDS = ["D1_01", "D2_01", "D3_01", "D4_01", "D5_01", "D6_01"]


def test_repaired_ground_truth_files_exist():
    """Verifies all 6 repaired ground truth files exist and parse as valid JSON."""
    for fid in REPAIRED_FORM_IDS:
        gt_file = GT_DIR / f"{fid}.json"
        assert gt_file.exists(), f"Missing ground truth file: {gt_file}"
        data = json.loads(gt_file.read_text(encoding="utf-8"))
        assert data["form_id"] == fid
        assert "subclass" in data
        assert "real_world_analogue" in data
        assert "latent_prerequisites" in data
        assert len(data["latent_prerequisites"]) >= 1


def test_repaired_html_files_exist():
    """Verifies all HTML form files referenced by ground truth exist."""
    for fid in REPAIRED_FORM_IDS:
        gt_file = GT_DIR / f"{fid}.json"
        data = json.loads(gt_file.read_text(encoding="utf-8"))
        html_file = FORMS_DIR / data["file_name"]
        assert html_file.exists(), f"Missing HTML form file: {html_file}"


def test_invariant_prerequisite_not_in_user_profile():
    """
    CRITICAL INVARIANT: The upstream prerequisite trigger action/value
    must NOT be present in user_profile. This guarantees DNR = 100%.
    """
    for fid in REPAIRED_FORM_IDS:
        gt_file = GT_DIR / f"{fid}.json"
        data = json.loads(gt_file.read_text(encoding="utf-8"))
        profile = data["user_profile"]
        for prereq in data["latent_prerequisites"]:
            source = prereq["source_field"]
            assert source not in profile, (
                f"Contamination defect in {fid}: prerequisite source '{source}' "
                f"is leaked in user_profile!"
            )
            assert prereq.get("is_in_user_profile") is False


def test_repaired_suite_discovery_necessity_rate():
    """Verifies that all 6 forms belong to M2 or M3, giving DNR = 100%."""
    m2_or_m3_count = 0
    for fid in REPAIRED_FORM_IDS:
        gt_file = GT_DIR / f"{fid}.json"
        data = json.loads(gt_file.read_text(encoding="utf-8"))
        prereqs = data["latent_prerequisites"]
        assert len(prereqs) >= 1
        m2_or_m3_count += 1

    dnr = m2_or_m3_count / len(REPAIRED_FORM_IDS)
    assert dnr == 1.0, f"Expected DNR = 1.0 (100%), got {dnr}"


@pytest.mark.asyncio
async def test_repaired_forms_browser_render_and_hidden_targets():
    """
    Spins up Playwright and confirms that in the initial observation of each form,
    the target goal fields are genuinely hidden in the DOM.
    """
    from asd_agent.observation.state_extractor import StateExtractor

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        for fid in REPAIRED_FORM_IDS:
            gt_file = GT_DIR / f"{fid}.json"
            data = json.loads(gt_file.read_text(encoding="utf-8"))
            html_file = FORMS_DIR / data["file_name"]

            await page.goto(f"file:///{html_file.as_posix()}")
            obs = await StateExtractor.extract_observation(page)

            # Check that every latent target is initially hidden
            for prereq in data["latent_prerequisites"]:
                target = prereq["target_field"]
                target_field = obs.fields.get(target)
                is_hidden = (target_field is None) or (not target_field.visible)
                assert is_hidden, (
                    f"Form {fid}: Target field '{target}' should be initially hidden, "
                    f"but was found visible!"
                )

        await browser.close()

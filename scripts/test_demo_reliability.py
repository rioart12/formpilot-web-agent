"""
Reliability test: Runs the canonical D1 demo 5 consecutive times on the live server
to verify 100% deterministic reproducibility before recording video.
"""

import asyncio
import time
import sys
from playwright.async_api import async_playwright

BASE_URL = "http://127.0.0.1:8000"
TARGET_URL = "/forms/d1_01_grant_scholarship.html"
TASK_INSTRUCTION = "Complete this grant application for Dr. Robert Chen at Stanford using grant code LAB-992."

async def run_single_demo_trial(trial_num):
    print(f"\n--- TRIAL {trial_num} START ---")
    start = time.time()
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(viewport={"width": 1920, "height": 1080})
        page = await context.new_page()

        await page.goto(f"{BASE_URL}/")
        await page.wait_for_selector("#input-target-url")

        # Type URL and task
        await page.fill("#input-target-url", "")
        await page.type("#input-target-url", TARGET_URL, delay=10)

        await page.fill("#input-task-instruction", "")
        await page.type("#input-task-instruction", TASK_INSTRUCTION, delay=10)

        # Check demo mode is enabled (auto-submits upon completion)
        is_demo = await page.is_checked("#check-demo-mode")
        if not is_demo:
            await page.click("#check-demo-mode")

        # Click Start FormPilot
        await page.click("#btn-start-product")

        # Wait for COMPLETE status or completion modal
        completed = False
        for _ in range(120): # up to 60 seconds
            status_text = await page.inner_text("#status-text")
            if "COMPLETE" in status_text.upper():
                completed = True
                break
            await asyncio.sleep(0.5)

        assert completed, f"Trial {trial_num} did not reach COMPLETE status"

        # Check completion modal
        modal_display = await page.eval_on_selector("#completion-modal", "el => window.getComputedStyle(el).display")
        assert modal_display != "none", f"Trial {trial_num} completion modal not visible"

        # Check iframe live values
        frame_el = await page.query_selector("#live-form-frame")
        frame = await frame_el.content_frame()
        applicant = await frame.input_value("#applicant_name")
        institution = await frame.input_value("#institution")
        track = await frame.input_value("#academic_track")
        grant_code = await frame.input_value("#grant_code")

        assert applicant == "Dr. Robert Chen", f"Unexpected applicant: {applicant}"
        assert institution == "Stanford", f"Unexpected institution: {institution}"
        assert track == "Postdoctoral Research", f"Unexpected track: {track}"
        assert grant_code == "LAB-992", f"Unexpected grant code: {grant_code}"

        # Check submission banner in frame
        succ = await frame.eval_on_selector("#submission_status", "el => window.getComputedStyle(el).display !== 'none'")
        assert succ, "Submission banner not visible in frame"

        duration = time.time() - start
        print(f"--- TRIAL {trial_num} SUCCESS in {duration:.2f}s ---")
        await context.close()
        await browser.close()
    return True

async def main():
    trials = 5
    print(f"Running {trials} consecutive reliability trials of canonical D1 demo...")
    for i in range(1, trials + 1):
        ok = await run_single_demo_trial(i)
        if not ok:
            print(f"FAILED on trial {i}")
            sys.exit(1)
        await asyncio.sleep(1)
    print(f"\n[SUCCESS] All {trials} canonical trials PASSED with 100% deterministic reproducibility.")

if __name__ == "__main__":
    asyncio.run(main())

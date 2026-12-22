"""
Capture end-to-end screenshots for FormPilot Product Mode (Phase 13C).
Saves images into experiments/product_e2e/ and the artifact directory.
"""

import asyncio
from pathlib import Path
from playwright.async_api import async_playwright

OUT_DIR = Path(__file__).resolve().parent.parent / "experiments" / "product_e2e"
ARTIFACT_DIR = Path("C:/Users/MyBook Hype AMD/.gemini/antigravity/brain/551e382f-843d-499a-9bf5-7d7f93805c6d")


async def capture_screenshots():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(viewport={"width": 1440, "height": 900})
        page = await context.new_page()

        async def save_shot(name):
            p1 = OUT_DIR / f"{name}.png"
            p2 = ARTIFACT_DIR / f"{name}.png"
            await page.screenshot(path=str(p1), full_page=False)
            await page.screenshot(path=str(p2), full_page=False)
            print(f"[Captured] {name} -> {p1}")

        # 1. Task Entry
        await page.goto("http://127.0.0.1:8000")
        await page.wait_for_selector("#btn-start-product")
        await asyncio.sleep(0.5)
        # Ensure demo auto-submit is unchecked so we can capture READY TO SUBMIT
        await page.uncheck("#check-demo-mode")
        await save_shot("e2e_01_d1_task_entry")

        # 2. Click Start FormPilot and capture inspection
        await page.click("#btn-start-product")
        await page.wait_for_selector(".event-tag.tag-inspect", timeout=10000)
        await asyncio.sleep(0.5)
        await save_shot("e2e_02_d1_inspected")

        # 3. Discovery: wait for VERIFY event or learned card
        await page.wait_for_selector(".event-tag.tag-verify, .dep-rule-card", timeout=15000)
        # Open evidence drawer
        btn_ev = await page.query_selector("#btn-toggle-evidence")
        if btn_ev:
            await btn_ev.click()
        await asyncio.sleep(0.8)
        await save_shot("e2e_03_d1_discovered")

        # 4. Ready to submit: wait for READY TO SUBMIT card
        await page.wait_for_selector("#submission-confirmation-card", state="visible", timeout=20000)
        await asyncio.sleep(0.5)
        await save_shot("e2e_04_d1_ready_to_submit")

        # 5. Confirm & Submit: click confirm button and wait for completion modal
        await page.click("#btn-confirm-submit")
        await page.wait_for_selector("#completion-modal", state="visible", timeout=15000)
        await asyncio.sleep(0.8)
        await save_shot("e2e_05_d1_completed")

        # Close modal
        await page.click("#btn-modal-close")
        await asyncio.sleep(0.5)

        # 6. D2 Session Isolation: Click D2 Wire Transfer preset pill
        wire_pill = await page.query_selector("button.preset-pill[data-title*='Wire Transfer']")
        if wire_pill:
            await wire_pill.click()
            await asyncio.sleep(0.5)
            # Re-check demo auto-submit
            await page.check("#check-demo-mode")
            await page.click("#btn-start-product")
            await page.wait_for_selector(".event-tag.tag-complete, #completion-modal", timeout=20000)
            await asyncio.sleep(1.0)
            await save_shot("e2e_06_d2_isolation")

        # 7. Missing Value Blocked: Enter incomplete task
        await page.goto("http://127.0.0.1:8000")
        await page.wait_for_selector("#btn-start-product")
        await page.fill("#input-target-url", "/forms/d1_01_grant_scholarship.html")
        await page.fill("#input-task-instruction", "Complete this grant application for Dr. Robert Chen at Stanford.")
        await page.uncheck("#check-demo-mode")
        await page.click("#btn-start-product")
        await page.wait_for_selector("#blocked-modal", state="visible", timeout=15000)
        await asyncio.sleep(0.8)
        await save_shot("e2e_07_missing_value_blocked")

        # 8. Invalid Input Blocked: Non-numeric amount
        await page.goto("http://127.0.0.1:8000")
        await page.wait_for_selector("#btn-start-product")
        await page.fill("#input-target-url", "/forms/d2_01_commercial_banking.html")
        await page.fill("#input-task-instruction", "Authorize wire transfer for Acme Global Inc with transfer amount abc.")
        await page.uncheck("#check-demo-mode")
        await page.click("#btn-start-product")
        await page.wait_for_selector("#blocked-modal", state="visible", timeout=15000)
        await asyncio.sleep(0.8)
        await save_shot("e2e_08_invalid_input_blocked")

        await context.close()
        await browser.close()
        print("All visual verification screenshots captured successfully.")


if __name__ == "__main__":
    asyncio.run(capture_screenshots())

"""
Capture Phase 17 visual redesign screenshots across desktop and laptop viewports.
Saves images to docs/design/screenshots/ and the artifact directory.
"""

import asyncio
from pathlib import Path
from playwright.async_api import async_playwright

DOCS_SHOTS_DIR = Path(__file__).resolve().parent.parent / "docs" / "design" / "screenshots"
ARTIFACT_DIR = Path("C:/Users/MyBook Hype AMD/.gemini/antigravity/brain/551e382f-843d-499a-9bf5-7d7f93805c6d")


async def capture_phase17_screenshots():
    DOCS_SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)

        async def save_shot(page, name):
            p1 = DOCS_SHOTS_DIR / f"{name}.png"
            p2 = ARTIFACT_DIR / f"{name}.png"
            await page.screenshot(path=str(p1), full_page=False)
            await page.screenshot(path=str(p2), full_page=False)
            print(f"[Captured] {name} -> {p1}")

        # 1. 1440x900 Context
        ctx_1440 = await browser.new_context(viewport={"width": 1440, "height": 900})
        page_1440 = await ctx_1440.new_page()

        await page_1440.goto("http://127.0.0.1:8000")
        await page_1440.wait_for_selector("#btn-start-product")
        await asyncio.sleep(0.5)

        # 1a. Landing hero view at 1440x900
        await save_shot(page_1440, "landing_1440")

        # 1b. Scroll down to workspace: empty workspace view at 1440x900
        workspace_el = await page_1440.query_selector("#workspace-section")
        if workspace_el:
            await workspace_el.scroll_into_view_if_needed()
            await asyncio.sleep(0.5)
        await save_shot(page_1440, "empty_workspace_1440")

        # 1c. Task Entered: Fill in custom natural language task
        target_input = await page_1440.query_selector("#input-target-url")
        task_input = await page_1440.query_selector("#input-task-instruction")
        if target_input and task_input:
            await target_input.fill("/forms/d1_01_grant_scholarship.html")
            await task_input.fill("Complete the grant application for Dr. Robert Chen at Stanford using lab grant code LAB-992.")
            await page_1440.uncheck("#check-demo-mode")
            await asyncio.sleep(0.5)
        await save_shot(page_1440, "task_entered_1440")

        # 1d. Click Start and capture active discovery
        await page_1440.click("#btn-start-product")
        # Wait for inspection and probe
        await page_1440.wait_for_selector(".event-tag.tag-probe, .event-tag.tag-inspect", timeout=10000)
        await asyncio.sleep(0.8)
        await save_shot(page_1440, "active_discovery_1440")

        # 1e. Verified state effect: Wait for learned dependency or verify event
        await page_1440.wait_for_selector(".product-dependency-card, .event-tag.tag-verify", timeout=15000)
        btn_ev = await page_1440.query_selector("#btn-toggle-evidence")
        if btn_ev:
            await btn_ev.click()
        await asyncio.sleep(0.8)
        await save_shot(page_1440, "verified_state_effect_1440")

        # 1f. Completion: Wait for confirmation card, confirm submit, and get completion modal
        await page_1440.wait_for_selector("#submission-confirmation-card", state="visible", timeout=20000)
        await page_1440.click("#btn-confirm-submit")
        await page_1440.wait_for_selector("#completion-modal", state="visible", timeout=15000)
        await asyncio.sleep(0.8)
        await save_shot(page_1440, "completion_1440")

        await ctx_1440.close()

        # 2. 1280x800 Context (Laptop viewport)
        ctx_1280 = await browser.new_context(viewport={"width": 1280, "height": 800})
        page_1280 = await ctx_1280.new_page()

        await page_1280.goto("http://127.0.0.1:8000")
        await page_1280.wait_for_selector("#btn-start-product")
        await asyncio.sleep(0.5)

        # 2a. Landing at 1280x800
        await save_shot(page_1280, "landing_1280")

        # 2b. Workspace at 1280x800
        ws_1280 = await page_1280.query_selector("#workspace-section")
        if ws_1280:
            await ws_1280.scroll_into_view_if_needed()
            await asyncio.sleep(0.5)
        await save_shot(page_1280, "empty_workspace_1280")

        await ctx_1280.close()
        await browser.close()
        print("Phase 17 screenshot capture completed successfully.")


if __name__ == "__main__":
    asyncio.run(capture_phase17_screenshots())

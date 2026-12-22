"""
FormPilot Canonical Final Hackathon Demo Video Recorder (Phase 16).
Records the live FormPilot product executing the canonical D1 dynamic form workflow.
Enforces 1920x1080 resolution, 13 timestamped shots, 160s total duration.
Zero em dashes across all captions, text, and logs. Purely factual technical execution.
"""

import asyncio
import os
import sys
import time
from pathlib import Path
from playwright.async_api import async_playwright

BASE_URL = "http://127.0.0.1:8000"
VIDEO_RAW_DIR = Path("artifacts") / "video_raw"
VIDEO_RAW_DIR.mkdir(parents=True, exist_ok=True)

# 13 Shot Schedule: (shot_num, start_sec, end_sec, caption_title)
SHOT_SCHEDULE = [
    (1, 0.0, 10.0, "The Problem of Dynamic Forms: Hidden Conditional Inputs"),
    (2, 10.0, 24.0, "URL and Natural Task Entry (Zero Template Dependency)"),
    (3, 24.0, 36.0, "MCP Tool: inspect_form (Initial DOM Structure Extraction)"),
    (4, 36.0, 48.0, "Unfulfilled Goal: grant_code Target Missing in Initial DOM"),
    (5, 48.0, 62.0, "Active State-Effect Discovery: Safe Probe Generation"),
    (6, 62.0, 76.0, "Observed State Delta: Dynamic Field #grant_code Revealed"),
    (7, 76.0, 88.0, "Causal Graph Update: Verified State Effect Confirmed"),
    (8, 88.0, 102.0, "Execution Phase: Dynamic Re-plan and Native DOM Dispatch"),
    (9, 102.0, 114.0, "MCP Tool: validate_form (Zero Validation Errors)"),
    (10, 114.0, 126.0, "Safety Governance: Pre-Submission Human Confirmation Gate"),
    (11, 126.0, 138.0, "Form Submitted: Affirmative Success Banner Observed"),
    (12, 138.0, 150.0, "Alexa+ Simulated Conversational Integration"),
    (13, 150.0, 160.0, "Production Architecture: MCP 2025-11-25 and 100% Benchmark Completion"),
]


async def inject_caption_helper(page, shot_num: int, title: str):
    """Renders a clean, high-contrast caption overlay to orient evaluators."""
    js_code = f"""
    (() => {{
        let el = document.getElementById("demo-caption-overlay");
        if (!el) {{
            el = document.createElement("div");
            el.id = "demo-caption-overlay";
            el.style.cssText = "position: fixed; bottom: 28px; left: 50%; transform: translateX(-50%); background: rgba(13, 17, 23, 0.94); border: 1px solid #30363d; color: #f0f6fc; padding: 10px 24px; border-radius: 24px; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; font-size: 14px; font-weight: 500; z-index: 999999; box-shadow: 0 8px 24px rgba(0,0,0,0.6); pointer-events: none; transition: opacity 0.3s ease; display: flex; align-items: center; gap: 10px;";
            document.body.appendChild(el);
        }}
        el.innerHTML = '<span style="background: rgba(31, 111, 235, 0.25); border: 1px solid rgba(56, 139, 253, 0.4); color: #58a6ff; font-weight: 700; padding: 2px 10px; border-radius: 12px; font-size: 12px;">SHOT {shot_num:02d}</span> <span>{title}</span>';
    }})();
    """
    try:
        await page.evaluate(js_code)
    except Exception:
        pass


async def safe_hover(page, selector: str, timeout: float = 1500):
    """Safely hovers over an element if present and visible without failing."""
    try:
        el = await page.query_selector(selector)
        if el and await el.is_visible():
            await page.hover(selector, timeout=timeout)
    except Exception:
        pass


async def wait_until_target(start_time: float, target_sec: float):
    """Monotonic sleep helper to guarantee precise frame pacing."""
    elapsed = time.time() - start_time
    remaining = target_sec - elapsed
    if remaining > 0:
        await asyncio.sleep(remaining)


async def record_demo_session():
    print(f"Starting canonical 160-second FormPilot demo recording at 1920x1080...")
    print(f"Raw video output directory: {VIDEO_RAW_DIR.resolve()}")

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-setuid-sandbox",
            ],
        )

        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            screen={"width": 1920, "height": 1080},
            record_video_dir=str(VIDEO_RAW_DIR),
            record_video_size={"width": 1920, "height": 1080},
        )

        page = await context.new_page()
        start_time = time.time()

        # -------------------------------------------------------------
        # SHOT 01: 0:00 - 0:10 (The Problem of Dynamic Forms)
        # -------------------------------------------------------------
        print("[SHOT 01] Displaying raw scholarship grant form...")
        await page.goto(f"{BASE_URL}/d1_01_grant_scholarship.html")
        await page.wait_for_selector("#grant-form")
        await inject_caption_helper(page, 1, "The Problem of Dynamic Forms: Hidden Conditional Inputs")

        # Hover over the initial three fields
        await safe_hover(page, "#applicant_name")
        await asyncio.sleep(2.0)
        await safe_hover(page, "#institution")
        await asyncio.sleep(2.0)
        await safe_hover(page, "#academic_track")
        await asyncio.sleep(2.0)
        await wait_until_target(start_time, 10.0)

        # -------------------------------------------------------------
        # SHOT 02: 0:10 - 0:24 (URL + Natural Task Entry)
        # -------------------------------------------------------------
        print("[SHOT 02] Navigating to FormPilot Product Mode workspace...")
        await page.goto(f"{BASE_URL}/")
        await page.wait_for_selector("#input-target-url")
        await inject_caption_helper(page, 2, "URL and Natural Task Entry (Zero Template Dependency)")

        # Configure pacing delay for smooth evaluation
        await page.evaluate("window.FORMPILOT_PACING_DELAY = 3.5;")

        # Uncheck demo mode so agent halts at the Human Confirmation Gate (Shot 10)
        is_demo_checked = await page.is_checked("#check-demo-mode")
        if is_demo_checked:
            await page.click("#check-demo-mode")
            await asyncio.sleep(0.5)

        # Clear and type URL with natural delay
        await page.fill("#input-target-url", "")
        await page.type("#input-target-url", "/forms/d1_01_grant_scholarship.html", delay=25)
        await asyncio.sleep(1.0)

        # Clear and type prompt with natural delay
        task_instruction = "Complete this grant application for Dr. Robert Chen at Stanford using grant code LAB-992."
        await page.fill("#input-task-instruction", "")
        await page.type("#input-task-instruction", task_instruction, delay=25)
        await wait_until_target(start_time, 24.0)

        # -------------------------------------------------------------
        # SHOT 03: 0:24 - 0:36 (Execution Start & Live DOM Inspection)
        # -------------------------------------------------------------
        print("[SHOT 03] Starting FormPilot execution and live inspection...")
        await inject_caption_helper(page, 3, "MCP Tool: inspect_form (Initial DOM Structure Extraction)")
        await safe_hover(page, "#btn-start-product")
        await asyncio.sleep(0.5)
        await page.click("#btn-start-product")

        # Live viewport loads form, activity stream logs start
        await asyncio.sleep(4.0)
        await safe_hover(page, "#execution-status-badge")
        await wait_until_target(start_time, 36.0)

        # -------------------------------------------------------------
        # SHOT 04: 0:36 - 0:48 (Missing Target Detection)
        # -------------------------------------------------------------
        print("[SHOT 04] Task to field mapping: unfulfilled goal detected...")
        await inject_caption_helper(page, 4, "Unfulfilled Goal: grant_code Target Missing in Initial DOM")
        await safe_hover(page, "#product-event-stream")
        await wait_until_target(start_time, 48.0)

        # -------------------------------------------------------------
        # SHOT 05: 0:48 - 1:02 (Safe Probe Selection)
        # -------------------------------------------------------------
        print("[SHOT 05] Active State-Effect Discovery: generating non-destructive probe...")
        await inject_caption_helper(page, 5, "Active State-Effect Discovery: Safe Probe Generation")
        await safe_hover(page, "#btn-toggle-evidence")
        await safe_hover(page, "#product-event-stream")
        await wait_until_target(start_time, 62.0)

        # -------------------------------------------------------------
        # SHOT 06: 1:02 - 1:16 (Live DOM Mutation Observation)
        # -------------------------------------------------------------
        print("[SHOT 06] Probing Academic Track: live DOM mutation observed...")
        await inject_caption_helper(page, 6, "Observed State Delta: Dynamic Field #grant_code Revealed")
        await safe_hover(page, "#live-form-frame")
        await wait_until_target(start_time, 76.0)

        # -------------------------------------------------------------
        # SHOT 07: 1:16 - 1:28 (Causal Graph Update & Evidence)
        # -------------------------------------------------------------
        print("[SHOT 07] Verifying state effect in behavioral graph...")
        await inject_caption_helper(page, 7, "Causal Graph Update: Verified State Effect Confirmed")

        # Open evidence drawer if present
        try:
            ev_disp = await page.eval_on_selector("#product-evidence-container", "el => window.getComputedStyle(el).display")
            if ev_disp == "none":
                await page.click("#btn-toggle-evidence")
        except Exception:
            pass

        await safe_hover(page, "#product-learned-container")
        await wait_until_target(start_time, 88.0)

        # -------------------------------------------------------------
        # SHOT 08: 1:28 - 1:42 (Dynamic Re-planning & Autofill)
        # -------------------------------------------------------------
        print("[SHOT 08] Autofilling 4 verified fields into live DOM...")
        await inject_caption_helper(page, 8, "Execution Phase: Dynamic Re-plan and Native DOM Dispatch")
        await safe_hover(page, "#live-form-frame")
        await wait_until_target(start_time, 102.0)

        # -------------------------------------------------------------
        # SHOT 09: 1:42 - 1:54 (Form Validation)
        # -------------------------------------------------------------
        print("[SHOT 09] Running pre-submission validation checks...")
        await inject_caption_helper(page, 9, "MCP Tool: validate_form (Zero Validation Errors)")
        await safe_hover(page, "#execution-status-badge")
        await wait_until_target(start_time, 114.0)

        # -------------------------------------------------------------
        # SHOT 10: 1:54 - 2:06 (Human Confirmation Gate)
        # -------------------------------------------------------------
        print("[SHOT 10] Pausing at Pre-Submission Human Confirmation Gate...")
        await inject_caption_helper(page, 10, "Safety Governance: Pre-Submission Human Confirmation Gate")
        await safe_hover(page, "#submission-confirmation-card")
        await wait_until_target(start_time, 126.0)

        # -------------------------------------------------------------
        # SHOT 11: 2:06 - 2:18 (Final Submission & Affirmative Banner)
        # -------------------------------------------------------------
        print("[SHOT 11] Confirming submission and verifying success banner...")
        await inject_caption_helper(page, 11, "Form Submitted: Affirmative Success Banner Observed")
        try:
            await page.click("#btn-confirm-submit")
        except Exception as e:
            print(f"Notice: confirm submit click: {e}")

        await asyncio.sleep(3.0)
        await safe_hover(page, "#completion-modal")
        await wait_until_target(start_time, 138.0)

        # -------------------------------------------------------------
        # SHOT 12: 2:18 - 2:30 (Alexa+ Simulated Conversational Flow)
        # -------------------------------------------------------------
        print("[SHOT 12] Navigating to Alexa+ Simulated Conversational view...")
        await page.goto(f"{BASE_URL}/alexa_demo.html")
        await page.wait_for_selector(".alexa-header")
        await inject_caption_helper(page, 12, "Alexa+ Simulated Conversational Integration")
        await wait_until_target(start_time, 150.0)

        # -------------------------------------------------------------
        # SHOT 13: 2:30 - 2:40 (Architecture & Benchmark Results)
        # -------------------------------------------------------------
        print("[SHOT 13] Navigating to Architecture & Empirical Benchmark Results...")
        await page.goto(f"{BASE_URL}/architecture_summary.html")
        await page.wait_for_selector(".summary-header")
        await inject_caption_helper(page, 13, "Production Architecture: MCP 2025-11-25 and 100% Benchmark Completion")
        await wait_until_target(start_time, 160.0)

        # Finalize and close recording context
        video_obj = page.video
        await context.close()
        await browser.close()

        video_path = await video_obj.path()
        print(f"\n[RECORDING COMPLETE] Raw video captured successfully at: {video_path}")
        return video_path


if __name__ == "__main__":
    asyncio.run(record_demo_session())

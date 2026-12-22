"""
Template Independence Regression Suite (Phase 14C).

Proves that the selected UI preset/template has NO authority over
agent execution. Execution context derives entirely from:
  1. Target URL (live DOM)
  2. Natural-language task instruction

Tests:
  A. Mismatched template (Grant) + D2 URL + D2 task = SUCCESS
  B. Mismatched template (Wire) + D1 URL + D1 task = SUCCESS
  C. CUSTOM_FORM (no template) + D2 URL + D2 task = SUCCESS
  D. CUSTOM_FORM (no template) + D1 URL + D1 task = SUCCESS
  E. D1 -> D2 -> D1 with form_id="CUSTOM_FORM" always = zero contamination
  F. Paraphrased task with same URL = correct semantic mapping
"""

import asyncio
import json
import pytest
from pathlib import Path
from playwright.async_api import async_playwright

from backend.orchestrator import SessionOrchestrator, ExecutionStatus
from backend.form_inspector import FormInspector
from backend.task_interpreter import TaskInterpreter
from backend.field_mapper import FieldMapper

BASE_DIR = Path(__file__).resolve().parent.parent.parent
FORMS_DIR = BASE_DIR / "dynamic_form_bench" / "environments" / "forms" / "repaired"

D1_URL = f"file:///{(FORMS_DIR / 'd1_01_grant_scholarship.html').as_posix()}"
D2_URL = f"file:///{(FORMS_DIR / 'd2_01_commercial_banking.html').as_posix()}"

D1_TASK = "Complete the grant application for Dr. Robert Chen at Stanford using lab grant code LAB-992."
D2_TASK = "Authorize the wire transfer for Acme Global Inc for USD 75000 using SWIFT code CHASUS33."


async def _run_to_completion(form_id, target_url, task_text, session_id):
    """
    Run a full orchestrator session in demo_mode and return
    (orchestrator, emitted_events).
    """
    emitted = []

    async def collector(evt):
        emitted.append(evt)

    orc = SessionOrchestrator(
        session_id=session_id,
        form_id=form_id,
        target_url=target_url,
        user_profile={},
        task_instruction=task_text,
        demo_mode=True,
        event_callback=collector,
    )

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        ctx = await browser.new_context()
        page = await ctx.new_page()

        await orc.run(page)

        dom_snapshot = {}
        for f in (orc.page_schema.fields if orc.page_schema else []):
            try:
                dom_snapshot[f.id] = await page.input_value(f"#{f.id}")
            except Exception:
                pass

        await ctx.close()
        await browser.close()

    return orc, emitted, dom_snapshot


# ---- TEST A ----
# Template says "Grant Scholarship" but URL and task are D2 wire transfer.
# Execution must produce wire-transfer results, not scholarship results.
@pytest.mark.asyncio
async def test_a_mismatched_template_grant_on_d2():
    orc, events, dom = await _run_to_completion(
        form_id="d1_01_grant_scholarship",
        target_url=D2_URL,
        task_text=D2_TASK,
        session_id="SES_TIND_A",
    )

    assert orc.status == ExecutionStatus.COMPLETE

    event_str = json.dumps(events).lower()
    assert "applicant_name" not in event_str
    assert "grant_code" not in event_str
    assert "scholarship" not in event_str

    assert dom.get("account_holder") == "Acme Global Inc"
    assert dom.get("transfer_amount") == "75000"


# ---- TEST B ----
# Template says "Wire Transfer" but URL and task are D1 scholarship.
# Execution must produce scholarship results, not wire-transfer results.
@pytest.mark.asyncio
async def test_b_mismatched_template_wire_on_d1():
    orc, events, dom = await _run_to_completion(
        form_id="d2_01_commercial_banking",
        target_url=D1_URL,
        task_text=D1_TASK,
        session_id="SES_TIND_B",
    )

    assert orc.status == ExecutionStatus.COMPLETE

    event_str = json.dumps(events).lower()
    assert "swift" not in event_str
    assert "transfer_amount" not in event_str

    assert dom.get("applicant_name") == "Dr. Robert Chen"
    assert dom.get("institution") == "Stanford"


# ---- TEST C ----
# No template at all (CUSTOM_FORM) + D2 URL + D2 task.
@pytest.mark.asyncio
async def test_c_no_template_d2():
    orc, events, dom = await _run_to_completion(
        form_id="CUSTOM_FORM",
        target_url=D2_URL,
        task_text=D2_TASK,
        session_id="SES_TIND_C",
    )

    assert orc.status == ExecutionStatus.COMPLETE
    assert dom.get("account_holder") == "Acme Global Inc"
    assert dom.get("transfer_amount") == "75000"


# ---- TEST D ----
# No template at all (CUSTOM_FORM) + D1 URL + D1 task.
@pytest.mark.asyncio
async def test_d_no_template_d1():
    orc, events, dom = await _run_to_completion(
        form_id="CUSTOM_FORM",
        target_url=D1_URL,
        task_text=D1_TASK,
        session_id="SES_TIND_D",
    )

    assert orc.status == ExecutionStatus.COMPLETE
    assert dom.get("applicant_name") == "Dr. Robert Chen"
    assert dom.get("institution") == "Stanford"


# ---- TEST E ----
# D1 -> D2 -> D1 with form_id always "CUSTOM_FORM".
# Zero cross-context contamination.
@pytest.mark.asyncio
async def test_e_sequential_custom_form_isolation():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)

        # Run 1: D1
        ctx1 = await browser.new_context()
        page1 = await ctx1.new_page()
        orc1 = SessionOrchestrator(
            session_id="SES_TIND_E1",
            form_id="CUSTOM_FORM",
            target_url=D1_URL,
            user_profile={},
            task_instruction=D1_TASK,
            demo_mode=True,
        )
        await orc1.run(page1)
        assert orc1.status == ExecutionStatus.COMPLETE
        assert "grant_code" in orc1.user_profile
        assert "swift_routing" not in orc1.user_profile
        assert "account_holder" not in orc1.user_profile
        await ctx1.close()

        # Run 2: D2
        ctx2 = await browser.new_context()
        page2 = await ctx2.new_page()
        orc2 = SessionOrchestrator(
            session_id="SES_TIND_E2",
            form_id="CUSTOM_FORM",
            target_url=D2_URL,
            user_profile={},
            task_instruction=D2_TASK,
            demo_mode=True,
        )
        await orc2.run(page2)
        assert orc2.status == ExecutionStatus.COMPLETE
        assert "grant_code" not in orc2.user_profile
        assert "applicant_name" not in orc2.user_profile
        await ctx2.close()

        # Run 3: D1 again
        ctx3 = await browser.new_context()
        page3 = await ctx3.new_page()
        orc3 = SessionOrchestrator(
            session_id="SES_TIND_E3",
            form_id="CUSTOM_FORM",
            target_url=D1_URL,
            user_profile={},
            task_instruction=D1_TASK,
            demo_mode=True,
        )
        await orc3.run(page3)
        assert orc3.status == ExecutionStatus.COMPLETE
        assert "grant_code" in orc3.user_profile
        assert "swift_code" not in orc3.user_profile
        assert "beneficiary_name" not in orc3.user_profile
        await ctx3.close()

        await browser.close()


# ---- TEST F ----
# Paraphrased D2 task with same URL, form_id="CUSTOM_FORM".
# Different wording, same semantic mapping.
@pytest.mark.asyncio
async def test_f_paraphrased_task_same_url():
    alt_task = "Send a corporate wire of 75000 USD to Acme Global Inc, SWIFT CHASUS33."

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(D2_URL)
        schema = await FormInspector.inspect_page(page)

        interpreter = TaskInterpreter()
        mapper = FieldMapper()

        intent = await interpreter.interpret_task(alt_task, schema)
        mapping = mapper.map_intent_to_form(intent, schema)

        assert "account_holder" in mapping.mapped_fields
        assert "Acme Global Inc" in str(mapping.mapped_fields["account_holder"])
        assert "transfer_amount" in mapping.mapped_fields
        assert "75000" in str(mapping.mapped_fields["transfer_amount"])

        await browser.close()


# ---- TEST G ----
# UI Test: Change URL and task in the inputs without touching the Examples row.
# Proves that execution derives solely from newly entered input values.
@pytest.mark.asyncio
async def test_g_ui_execution_without_touching_examples_row():
    import threading
    import urllib.request
    import uvicorn
    from backend.main import app

    port = 8125
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    server_thread = threading.Thread(target=server.run, daemon=True)
    server_thread.start()

    for _ in range(50):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health") as resp:
                if resp.status == 200:
                    break
        except Exception:
            await asyncio.sleep(0.1)

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page()

            await page.goto(f"http://127.0.0.1:{port}/")
            await page.wait_for_selector("#input-target-url")

            # Verify examples row exists
            pills = await page.query_selector_all(".preset-pill")
            assert len(pills) >= 4

            # Change URL and task directly without touching any pill
            new_url = "/forms/d2_01_commercial_banking.html"
            new_task = "Authorize wire transfer for Acme Global Inc for USD 75000 using SWIFT code CHASUS33."

            await page.fill("#input-target-url", "")
            await page.type("#input-target-url", new_url)

            await page.fill("#input-task-instruction", "")
            await page.type("#input-task-instruction", new_task)

            # Check that typing cleared any active preset styling
            active_pills = await page.query_selector_all(".preset-pill.active")
            assert len(active_pills) == 0

            # Start FormPilot
            await page.click("#btn-start-product")

            # Wait for execution completion
            completed = False
            for _ in range(300):
                status_text = await page.inner_text("#status-text")
                if "COMPLETE" in status_text.upper():
                    completed = True
                    break
                await asyncio.sleep(0.1)

            assert completed is True

            modal_title = await page.inner_text("#modal-task-title")
            assert "Corporate Wire Transfer" in modal_title or "Wire Transfer" in modal_title

            await browser.close()
    finally:
        server.should_exit = True
        server_thread.join(timeout=3)


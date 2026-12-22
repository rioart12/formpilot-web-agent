"""
End-to-End Product Flow Validation Suite for FormPilot (Phase 13C).
Validates the complete Product Mode user journey:
URL + NATURAL TASK -> INSPECTION -> MAPPING -> ASD DISCOVERY -> AUTOFILL -> VALIDATION -> CONFIRMATION -> SUBMISSION

Tests:
1. D1 Natural URL Flow (Single-hop discovery, confirmation card, affirmative submission)
2. D2 Natural URL Flow (Corporate wire transfer, context isolation, DOM verification)
3. D1 -> D2 -> D1 Sequential Context Repeat (Zero cross-session contamination)
4. Natural Language Paraphrasing Robustness (5 distinct sentence structures)
5. Missing Required Value (Graceful pause, user alert, no invented data)
6. Ambiguous Field Mapping (Clarification request, AMBIGUOUS event, no guessing)
7. Incompatible Input Value (Numeric type rejection, safe stop)
8. Unsupported Page (CAPTCHA / payment detection, concise explanation, safe stop)
"""

import asyncio
import json
import pytest
from pathlib import Path
from playwright.async_api import async_playwright

from backend.orchestrator import SessionOrchestrator, ExecutionStatus
from backend.form_inspector import FormInspector, PageFormSchema, FormFieldModel, ActionModel
from backend.task_interpreter import TaskInterpreter
from backend.field_mapper import FieldMapper
from backend.url_safety import URLSafetyValidator, PageSupportLevel

BASE_DIR = Path(__file__).resolve().parent.parent.parent
FORMS_DIR = BASE_DIR / "dynamic_form_bench" / "environments" / "forms" / "repaired"


@pytest.mark.asyncio
async def test_d1_natural_url_flow():
    """
    Test 1: Normal Product Mode flow on D1 (Grant Scholarship).
    Enforces user confirmation before submission (demo_mode=False).
    Verifies actual browser values, affirmative confirmation banner, and learned summary.
    """
    target_form = FORMS_DIR / "d1_01_grant_scholarship.html"
    target_url = f"file:///{target_form.as_posix()}"
    task_text = "Complete the grant application for Dr. Robert Chen at Stanford using lab grant code LAB-992."

    emitted_events = []

    async def event_collector(evt):
        emitted_events.append(evt)

    orchestrator = SessionOrchestrator(
        session_id="SES_E2E_D1",
        form_id="d1_01_grant_scholarship",
        target_url=target_url,
        user_profile={},
        task_instruction=task_text,
        demo_mode=False,
        event_callback=event_collector,
    )

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        # Run orchestrator in background task so we can simulate human confirmation
        run_task = asyncio.create_task(orchestrator.run(page))

        # Wait until orchestrator pauses at READY_TO_SUBMIT
        for _ in range(100):
            if orchestrator.status == ExecutionStatus.READY_TO_SUBMIT:
                break
            await asyncio.sleep(0.05)

        assert orchestrator.status == ExecutionStatus.READY_TO_SUBMIT

        # Verify confirmation event occurred
        ready_events = [e for e in emitted_events if e.get("type") == "READY"]
        assert len(ready_events) == 1
        assert ready_events[0]["details"]["demo_mode"] is False

        # Verify actual browser DOM state before final submission
        name_val = await page.input_value("#applicant_name")
        inst_val = await page.input_value("#institution")
        track_val = await page.input_value("#academic_track")
        code_val = await page.input_value("#grant_code")

        assert name_val == "Dr. Robert Chen"
        assert inst_val == "Stanford"
        assert track_val == "Postdoctoral Research"
        assert code_val == "LAB-992"

        # Verify discovery occurred
        verify_events = [e for e in emitted_events if e.get("type") == "VERIFY"]
        assert len(verify_events) >= 1
        rule = verify_events[0]["details"]
        assert rule["source"] == "academic_track"
        assert rule["target"] == "grant_code"
        assert rule["condition_value"] == "Postdoctoral Research"

        # Simulate human clicking "Confirm & Submit"
        orchestrator.confirm_submit()

        # Await completion
        await asyncio.wait_for(run_task, timeout=10.0)

        assert orchestrator.status == ExecutionStatus.COMPLETE

        # Verify affirmative submission banner is actually visible in live DOM
        is_succ_visible = await page.evaluate("""() => {
            const el = document.getElementById('submission_status');
            if (!el) return false;
            const style = window.getComputedStyle(el);
            return style.display !== 'none' && style.visibility !== 'hidden';
        }""")
        assert is_succ_visible is True

        submit_events = [e for e in emitted_events if e.get("type") == "SUBMIT"]
        assert len(submit_events) == 1
        assert submit_events[0]["details"]["dom_verified"] is True

        await context.close()
        await browser.close()


@pytest.mark.asyncio
async def test_d2_natural_url_flow():
    """
    Test 2: Normal Product Mode flow on D2 (Commercial Banking Wire Transfer).
    Verifies banking context only, zero academic keywords, and correct wire transfer execution.
    """
    target_form = FORMS_DIR / "d2_01_commercial_banking.html"
    target_url = f"file:///{target_form.as_posix()}"
    task_text = "Authorize the wire transfer for Acme Global Inc for USD 75000 using SWIFT code CHASUS33."

    emitted_events = []

    async def event_collector(evt):
        emitted_events.append(evt)

    orchestrator = SessionOrchestrator(
        session_id="SES_E2E_D2",
        form_id="d2_01_commercial_banking",
        target_url=target_url,
        user_profile={},
        task_instruction=task_text,
        demo_mode=False,
        event_callback=event_collector,
    )

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        run_task = asyncio.create_task(orchestrator.run(page))

        for _ in range(100):
            if orchestrator.status == ExecutionStatus.READY_TO_SUBMIT:
                break
            await asyncio.sleep(0.05)

        assert orchestrator.status == ExecutionStatus.READY_TO_SUBMIT

        # Check that NO academic/scholarship concepts exist in any event
        event_str = json.dumps(emitted_events).lower()
        assert "applicant_name" not in event_str
        assert "grant_code" not in event_str
        assert "scholarship" not in event_str
        assert "postdoctoral" not in event_str

        # Authorize submission
        orchestrator.confirm_submit()
        await asyncio.wait_for(run_task, timeout=10.0)

        assert orchestrator.status == ExecutionStatus.COMPLETE

        # Verify live DOM contains wire transfer values and confirmation
        holder_val = await page.input_value("#account_holder")
        amt_val = await page.input_value("#transfer_amount")
        assert holder_val == "Acme Global Inc"
        assert amt_val == "75000"

        is_succ_visible = await page.evaluate("""() => {
            const el = document.getElementById('submission_status');
            if (!el) return false;
            const style = window.getComputedStyle(el);
            return style.display !== 'none' && style.visibility !== 'hidden';
        }""")
        assert is_succ_visible is True

        await context.close()
        await browser.close()


@pytest.mark.asyncio
async def test_d1_d2_d1_context_repeat():
    """
    Test 3: Sequential D1 -> D2 -> D1 execution without process restart.
    Proves zero cross-session state leakage across runs.
    """
    d1_url = f"file:///{(FORMS_DIR / 'd1_01_grant_scholarship.html').as_posix()}"
    d2_url = f"file:///{(FORMS_DIR / 'd2_01_commercial_banking.html').as_posix()}"

    d1_task = "Complete the grant application for Dr. Robert Chen at Stanford using lab grant code LAB-992."
    d2_task = "Authorize wire transfer for Acme Global Inc for USD 75000 with SWIFT code CHASUS33."

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)

        # Run 1: D1
        ctx1 = await browser.new_context()
        page1 = await ctx1.new_page()
        orc1 = SessionOrchestrator(
            session_id="SES_REP_1_D1",
            form_id="d1_01_grant_scholarship",
            target_url=d1_url,
            user_profile={},
            task_instruction=d1_task,
            demo_mode=True,
        )
        await orc1.run(page1)
        assert orc1.status == ExecutionStatus.COMPLETE
        assert "grant_code" in orc1.user_profile
        assert "swift_routing" not in orc1.user_profile
        await ctx1.close()

        # Run 2: D2
        ctx2 = await browser.new_context()
        page2 = await ctx2.new_page()
        orc2 = SessionOrchestrator(
            session_id="SES_REP_2_D2",
            form_id="d2_01_commercial_banking",
            target_url=d2_url,
            user_profile={},
            task_instruction=d2_task,
            demo_mode=True,
        )
        await orc2.run(page2)
        assert orc2.status == ExecutionStatus.COMPLETE
        assert "grant_code" not in orc2.user_profile
        assert "swift_routing" in orc2.user_profile or "account_holder" in orc2.user_profile
        assert "applicant_name" not in orc2.user_profile
        await ctx2.close()

        # Run 3: D1 again
        ctx3 = await browser.new_context()
        page3 = await ctx3.new_page()
        orc3 = SessionOrchestrator(
            session_id="SES_REP_3_D1",
            form_id="d1_01_grant_scholarship",
            target_url=d1_url,
            user_profile={},
            task_instruction=d1_task,
            demo_mode=True,
        )
        await orc3.run(page3)
        assert orc3.status == ExecutionStatus.COMPLETE
        assert "grant_code" in orc3.user_profile
        assert "swift_code" not in orc3.user_profile
        assert "beneficiary_name" not in orc3.user_profile
        await ctx3.close()

        await browser.close()


@pytest.mark.asyncio
async def test_natural_language_paraphrasing_5_variants():
    """
    Test 4: 5 distinct natural language phrasings for the D1 scholarship task.
    Verifies that all variants normalize into equivalent structured intent and field mapping.
    """
    variants = [
        "Complete the grant application for Dr. Robert Chen at Stanford using lab grant code LAB-992.",
        "Please submit the grant form for Dr. Robert Chen from Stanford with lab code LAB-992.",
        "Fill out this application using Robert Chen, Stanford, and LAB-992.",
        "Handle the scholarship grant application for Dr. Robert Chen at Stanford. The lab code is LAB-992.",
        "Register Dr. Robert Chen from Stanford using LAB-992 for the grant application.",
    ]

    target_form = FORMS_DIR / "d1_01_grant_scholarship.html"
    target_url = f"file:///{target_form.as_posix()}"

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(target_url)
        schema = await FormInspector.inspect_page(page)

        interpreter = TaskInterpreter()
        mapper = FieldMapper()

        for idx, phrasing in enumerate(variants, start=1):
            intent = await interpreter.interpret_task(phrasing, schema)
            mapping = mapper.map_intent_to_form(intent, schema)

            # Assert key fields resolved
            assert "applicant_name" in mapping.mapped_fields, f"Variant {idx} failed to map applicant_name"
            assert "Robert Chen" in str(mapping.mapped_fields["applicant_name"]), f"Variant {idx} applicant name value mismatch"
            assert "institution" in mapping.mapped_fields, f"Variant {idx} failed to map institution"
            assert "Stanford" in str(mapping.mapped_fields["institution"]), f"Variant {idx} institution value mismatch"

            # Check lab grant code recognized in mapped or unmapped/hidden
            all_known = dict(mapping.mapped_fields)
            all_known.update(mapping.unmapped_intent_values)
            has_code = any("LAB-992" in str(v) for v in all_known.values())
            assert has_code is True, f"Variant {idx} failed to capture grant code LAB-992"

        await browser.close()


@pytest.mark.asyncio
async def test_missing_value_handled_safely():
    """
    Test 5: Omitted grant code in D1 instruction.
    Task provides applicant and institution, but no grant code.
    FormPilot must NOT hallucinate a code. It must pause with a clear prompt.
    """
    target_form = FORMS_DIR / "d1_01_grant_scholarship.html"
    target_url = f"file:///{target_form.as_posix()}"
    incomplete_task = "Complete this grant application for Dr. Robert Chen at Stanford."

    emitted_events = []

    async def event_collector(evt):
        emitted_events.append(evt)

    orc = SessionOrchestrator(
        session_id="SES_MISSING_VAL",
        form_id="d1_01_grant_scholarship",
        target_url=target_url,
        user_profile={},
        task_instruction=incomplete_task,
        demo_mode=True,
    )
    orc.event_callback = event_collector

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()

        success = await orc.run(page)

        # Execution must NOT succeed blindly with a hallucinated code
        assert success is False
        assert orc.status == ExecutionStatus.BLOCKED

        # Verify user prompt event
        val_failed_events = [e for e in emitted_events if e.get("type") == "VALIDATION_FAILED"]
        assert len(val_failed_events) >= 1
        msg = val_failed_events[0]["summary"]
        assert "grant code" in msg.lower() or "institutional lab grant code" in msg.lower()
        assert "isn't present in your instruction" in msg.lower() or "missing" in msg.lower()

        await browser.close()


@pytest.mark.asyncio
async def test_ambiguous_field_mapping():
    """
    Test 6: Ambiguous field mapping detection.
    When two fields compete equally, FormPilot must record AMBIGUOUS and not guess.
    """
    schema = PageFormSchema(
        page_url="http://example.com/test",
        page_title="Institution Selector",
        fields=[
            FormFieldModel(id="affiliated_institution", label="Affiliated Institution", type="text", required=True, visible=True),
            FormFieldModel(id="previous_institution", label="Previous Institution", type="text", required=True, visible=True),
        ],
        actions=[ActionModel(id="btn_submit", text="Submit", type="button")],
    )

    task = "Use Stanford."
    interpreter = TaskInterpreter()
    intent = await interpreter.interpret_task(task, schema)

    mapper = FieldMapper()
    mapping = mapper.map_intent_to_form(intent, schema)

    # Both fields match 'institution' equally well
    assert len(mapping.ambiguous_fields) > 0 or len(mapping.missing_required_fields) > 0
    assert mapping.is_valid is False


@pytest.mark.asyncio
async def test_invalid_value_rejection():
    """
    Test 7: Incompatible input rejection.
    Providing a non-numeric string for a numeric field must halt safely with an error message.
    """
    schema = PageFormSchema(
        page_url="http://example.com/test_loan",
        page_title="Loan Application",
        fields=[
            FormFieldModel(id="requested_amount", label="Requested Amount", type="number", required=True, visible=True),
        ],
        actions=[ActionModel(id="submit", text="Submit", type="button")],
    )

    task = "Request loan amount abc."
    interpreter = TaskInterpreter()
    intent = await interpreter.interpret_task(task, schema)

    mapper = FieldMapper()
    mapping = mapper.map_intent_to_form(intent, schema)

    assert "requested_amount" in mapping.invalid_fields
    err_msg = mapping.invalid_fields["requested_amount"]
    assert "must be numeric" in err_msg.lower()
    assert mapping.is_valid is False


@pytest.mark.asyncio
async def test_unsupported_page_handling():
    """
    Test 8: Unsupported page detection (e.g. CAPTCHA, payment wall).
    FormPilot classifies the page as UNSUPPORTED and halts with a concise explanation.
    """
    validator = URLSafetyValidator(allow_local_dev=True)

    captcha_html = """
    <html>
      <head><title>Verify You Are Human</title></head>
      <body>
        <form>
          <div class="g-recaptcha" data-sitekey="xyz"></div>
          <button type="submit">Verify</button>
        </form>
      </body>
    </html>
    """

    support_level, reason = validator.classify_page_content(captcha_html, page_title="Verify You Are Human")
    assert support_level == PageSupportLevel.UNSUPPORTED
    assert "CAPTCHA verification" in reason

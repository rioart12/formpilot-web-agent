"""
Test Suite for FormPilot Phase 13A: Natural Task + Live URL Autofill.
Tests URL safety, natural task interpretation across 10 phrasing variations,
deterministic field mapping, hidden dependency discovery, submission safety, and MCP tools.
"""

import pytest
import asyncio
from pathlib import Path

from backend.url_safety import URLSafetyValidator, PageSupportLevel
from backend.task_interpreter import TaskInterpreter, TaskIntent
from backend.field_mapper import FieldMapper, MappingResult
from backend.form_inspector import FormInspector, PageFormSchema, FormFieldModel
from mcp.server import FormPilotMCPServer


# ---------------------------------------------------------------------------
# Test 1: URL Safety & Security Layer
# ---------------------------------------------------------------------------

def test_url_safety_allowed_schemes():
    validator = URLSafetyValidator(allow_local_dev=True)

    # Valid URLs
    is_safe, norm, err = validator.validate_url("http://localhost:8000/forms/d1_01_grant_scholarship.html")
    assert is_safe is True
    assert err is None

    is_safe, norm, err = validator.validate_url("https://example.com/apply")
    assert is_safe is True

    # Prohibited schemes
    is_safe, _, err = validator.validate_url("file:///etc/passwd")
    assert is_safe is False
    assert "Prohibited" in err

    is_safe, _, err = validator.validate_url("gopher://example.com")
    assert is_safe is False
    assert "Prohibited URL scheme" in err

    is_safe, _, err = validator.validate_url("javascript:alert(1)")
    assert is_safe is False

    is_safe, _, err = validator.validate_url("data:text/html,<html>")
    assert is_safe is False

    is_safe, _, err = validator.validate_url("ftp://ftp.example.com")
    assert is_safe is False


def test_url_safety_ssrf_metadata_blocking():
    validator = URLSafetyValidator(allow_local_dev=True)

    # AWS/Cloud metadata
    is_safe, _, err = validator.validate_url("http://169.254.169.254/latest/meta-data")
    assert is_safe is False
    assert "Forbidden cloud metadata" in err or "restricted" in err

    is_safe, _, err = validator.validate_url("http://metadata.google.internal/computeMetadata")
    assert is_safe is False


def test_url_safety_unsupported_services():
    validator = URLSafetyValidator()

    # Checkout / CAPTCHA URLs
    is_safe, _, err = validator.validate_url("https://checkout.stripe.com/pay/cs_test_123")
    assert is_safe is False
    assert "unsupported" in err.lower()


def test_page_support_classification():
    validator = URLSafetyValidator()

    # Standard form HTML
    html_ok = "<html><body><form><input id='name'/><button type='submit'>Submit</button></form></body></html>"
    level, _ = validator.classify_page_content(html_ok)
    assert level == PageSupportLevel.SUPPORTED

    # CAPTCHA HTML
    html_captcha = "<html><body><div class='g-recaptcha'></div></body></html>"
    level, reason = validator.classify_page_content(html_captcha)
    assert level == PageSupportLevel.UNSUPPORTED
    assert "CAPTCHA" in reason

    # Payment HTML
    html_pay = "<html><body><div class='stripe-element'></div></body></html>"
    level, reason = validator.classify_page_content(html_pay)
    assert level == PageSupportLevel.UNSUPPORTED
    assert "payment" in reason.lower()


# ---------------------------------------------------------------------------
# Test 2: Natural Task Matrix (10 Variations of the Same Task)
# ---------------------------------------------------------------------------

TASK_VARIATIONS = [
    "Complete the grant form for Dr. Robert Chen at Stanford. The lab grant code is LAB-992.",
    "Please register Dr. Robert Chen from Stanford and use LAB-992 for the grant code.",
    "Fill out this scholarship form using Robert Chen, Stanford, and LAB-992.",
    "Submit the grant application for Dr. Robert Chen from Stanford with lab code LAB-992.",
    "Handle this grant application for Robert Chen at Stanford. Use LAB-992.",
    "Apply for research funding on behalf of Robert Chen, Stanford University, grant reference LAB-992.",
    "Process scholarship submission: applicant Dr. Robert Chen, Stanford, lab token LAB-992.",
    "Complete application with Dr. Robert Chen (Stanford) and code LAB-992.",
    "Form submission needed for Dr. Robert Chen representing Stanford. Lab grant code is LAB-992.",
    "Submit scholarship for Dr. Robert Chen, institution Stanford, code LAB-992.",
]


@pytest.mark.asyncio
async def test_task_interpreter_multi_phrasing_matrix():
    interpreter = TaskInterpreter()

    for idx, phrasing in enumerate(TASK_VARIATIONS, 1):
        intent = await interpreter.interpret_task(phrasing)
        values = intent.field_values

        # Must extract applicant name
        assert "applicant_name" in values or "full_name" in values, f"Variation {idx} failed name extraction: {phrasing}"
        name_val = values.get("applicant_name") or values.get("full_name")
        assert "Chen" in name_val, f"Variation {idx} did not extract Chen: {name_val}"

        # Must extract institution
        assert "institution" in values or "university" in values, f"Variation {idx} failed institution extraction: {phrasing}"
        inst_val = values.get("institution") or values.get("university")
        assert "Stanford" in inst_val, f"Variation {idx} did not extract Stanford: {inst_val}"

        # Must extract grant code
        assert "lab_grant_code" in values or "code" in values or "grant_code" in values, f"Variation {idx} failed code extraction: {phrasing}"
        code_val = values.get("lab_grant_code") or values.get("grant_code") or values.get("code")
        assert "LAB-992" in code_val, f"Variation {idx} did not extract LAB-992: {code_val}"


# ---------------------------------------------------------------------------
# Test 3: Deterministic Field Mapping & Option Resolution
# ---------------------------------------------------------------------------

def test_field_mapper_direct_and_select_matching():
    mapper = FieldMapper()

    schema = PageFormSchema(
        page_url="http://localhost:8000/form",
        page_title="Scholarship Form",
        fields=[
            FormFieldModel(id="applicant_name", label="Principal Investigator Name", type="text", required=True),
            FormFieldModel(
                id="institution",
                label="Affiliated Institution",
                type="select",
                required=True,
                options=[
                    {"value": "Harvard", "text": "Harvard University"},
                    {"value": "Stanford", "text": "Stanford University"},
                    {"value": "MIT", "text": "Massachusetts Institute of Technology"},
                ],
            ),
        ],
    )

    intent = TaskIntent(
        objective="apply for grant",
        field_values={"applicant_name": "Dr. Robert Chen", "institution": "Stanford University"},
    )

    res = mapper.map_intent_to_form(intent, schema)
    assert res.is_valid is True
    assert res.mapped_fields["applicant_name"] == "Dr. Robert Chen"
    assert res.mapped_fields["institution"] == "Stanford"
    assert len(res.ambiguous_fields) == 0


def test_field_mapper_hidden_dependency_detection():
    mapper = FieldMapper()

    # Form initially only has applicant_name and institution visible; grant_code is not yet in DOM
    schema = PageFormSchema(
        page_url="http://localhost:8000/form",
        page_title="Scholarship Form",
        fields=[
            FormFieldModel(id="applicant_name", label="Applicant Name", type="text", required=True),
            FormFieldModel(id="institution", label="Institution", type="text", required=True),
        ],
    )

    # Intent provides grant_code
    intent = TaskIntent(
        objective="apply",
        field_values={
            "applicant_name": "Robert Chen",
            "institution": "Stanford",
            "lab_grant_code": "LAB-992",
        },
    )

    res = mapper.map_intent_to_form(intent, schema)
    # lab_grant_code should be detected as a hidden required field!
    assert "lab_grant_code" in res.hidden_required_fields


def test_field_mapper_ambiguity_detection():
    mapper = FieldMapper()

    # Form has two department fields with identical similarity
    schema = PageFormSchema(
        page_url="http://localhost:8000/form",
        page_title="Ambiguous Form",
        fields=[
            FormFieldModel(id="dept_primary", label="Academic Department", type="text"),
            FormFieldModel(id="dept_secondary", label="Academic Department", type="text"),
        ],
    )

    intent = TaskIntent(
        objective="fill",
        field_values={"academic_department": "Computer Science"},
    )

    res = mapper.map_intent_to_form(intent, schema)
    # Must flag ambiguity instead of guessing
    assert "academic_department" in res.ambiguous_fields
    assert res.is_valid is False


# ---------------------------------------------------------------------------
# Test 4: MCP Product Tool Integration
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_mcp_product_tools():
    mcp_server = FormPilotMCPServer()

    # Tool 0: inspect_url
    url_res = await mcp_server.inspect_url("http://localhost:8000/forms/d1_01_grant_scholarship.html")
    assert url_res["is_safe"] is True
    assert url_res["support_level"] == "SUPPORTED"

    bad_url_res = await mcp_server.inspect_url("file:///etc/shadow")
    assert bad_url_res["is_safe"] is False
    assert "Prohibited" in bad_url_res["rejection_reason"]

    # Tool 0b: interpret_task
    task_res = await mcp_server.interpret_task(
        "Complete scholarship application for Dr. Robert Chen at Stanford using LAB-992"
    )
    assert "field_values" in task_res
    assert "LAB-992" in str(task_res["field_values"])

    # Tool 0c: map_task_to_fields
    mock_schema = {
        "page_url": "http://localhost:8000/test",
        "page_title": "Test Form",
        "fields": [
            {"id": "applicant_name", "label": "Full Name", "type": "text", "required": True, "visible": True, "enabled": True, "value": "", "options": []},
            {"id": "institution", "label": "University", "type": "text", "required": True, "visible": True, "enabled": True, "value": "", "options": []},
        ],
        "forms": [],
        "actions": [],
    }
    mapping_res = await mcp_server.map_task_to_fields(task_res, mock_schema)
    assert "applicant_name" in mapping_res["mapped_fields"]
    assert "institution" in mapping_res["mapped_fields"]

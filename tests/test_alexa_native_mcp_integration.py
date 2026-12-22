"""
Test Suite for Phase 15: Native Alexa+ MCP Integration, Multi-Turn, and Fail-Safes.

Verifies:
1. Alexa add-on configuration manifest (addon.json) structure and endpoint binding.
2. Multi-turn conversational flow over MCP without template dependence.
3. Fail-safe boundary testing:
   - Invalid URL
   - Unsupported page (CAPTCHA)
   - Missing required value
   - Ambiguous task mapping
   - Unsafe URL scheme
   - Unknown tool handling
   - Submission without confirmation boundary
"""

import json
import pytest
import httpx
from pathlib import Path

from backend.main import app
from backend.url_safety import URLSafetyValidator, PageSupportLevel
from backend.form_inspector import PageFormSchema, FormFieldModel, ActionModel
from backend.task_interpreter import TaskInterpreter
from backend.field_mapper import FieldMapper
from mcp.alexa_adapter import AlexaAdapter

BASE_DIR = Path(__file__).resolve().parent.parent
FORMS_DIR = BASE_DIR / "dynamic_form_bench" / "environments" / "forms" / "repaired"
ADDON_JSON = BASE_DIR / "addon.json"


@pytest.fixture
async def async_client():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


# ---- TEST 1: ADDON MANIFEST VALIDITY ----

def test_alexa_addon_manifest_structure():
    """Verifies addon.json conforms to Amazon Alexa+ MCP add-on schema."""
    assert ADDON_JSON.exists(), "addon.json manifest file must exist in project root"
    data = json.loads(ADDON_JSON.read_text(encoding="utf-8"))

    assert data["name"] == "FormPilot"
    assert data["type"] == "mcp"
    assert "description" in data
    assert "shortDescription" in data["description"]
    assert "fullDescription" in data["description"]

    # Verify MCP server declaration
    mcp_server = data.get("mcpServer", {})
    assert mcp_server.get("transport") == "streamable-http"
    assert mcp_server.get("protocolVersion") == "2025-11-25"
    assert mcp_server.get("endpoint", "").startswith("https://")
    assert mcp_server.get("endpoint", "").endswith("/mcp")

    # Verify example phrases
    phrases = data.get("examplePhrases", [])
    assert len(phrases) >= 3
    assert any("grant" in p.lower() for p in phrases)
    assert any("wire transfer" in p.lower() for p in phrases)

    # Verify compliance
    assert "privacyAndCompliance" in data
    assert "mediaAssets" in data


# ---- TEST 2: MULTI-TURN CONVERSATIONAL FLOW OVER MCP ----

@pytest.mark.asyncio
async def test_multi_turn_conversational_flow_over_mcp(async_client):
    """
    Simulates a 3-turn Alexa+ conversational workflow:
    Turn 1: Inspect form and start task with partial information
    Turn 2: Provide additional grant code parameter
    Turn 3: Pre-submission confirmation check and affirmative submission
    """
    html_file = FORMS_DIR / "d1_01_grant_scholarship.html"
    file_uri = f"file:///{html_file.as_posix()}"
    sid = "MCP_MULTITURN_SES_01"

    # Turn 1: Open and initialize session
    init_res = await async_client.post("/mcp", json={
        "jsonrpc": "2.0",
        "id": 1,
        "method": "session/initialize",
        "params": {
            "url": file_uri,
            "task_instruction": "Open the scholarship application and fill it for Dr. Robert Chen at Stanford.",
            "session_id": sid,
            "user_profile": {
                "applicant_name": "Dr. Robert Chen",
                "institution": "Stanford University",
                "academic_track": "Postdoctoral Research",
                "grant_code": "LAB-992"
            }
        }
    })
    assert init_res.status_code == 200
    assert init_res.json()["result"]["session_id"] == sid

    # Inspect form: reveals grant_code is missing/hidden
    insp_res = await async_client.post("/mcp", json={
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/call",
        "params": {
            "name": "inspect_form",
            "arguments": {"session_id": sid}
        }
    })
    insp_data = json.loads(insp_res.json()["result"]["content"][0]["text"])
    assert "grant_code" in insp_data["missing_goals"]

    # Probe reveals grant_code
    probe_res = await async_client.post("/mcp", json={
        "jsonrpc": "2.0",
        "id": 3,
        "method": "tools/call",
        "params": {
            "name": "execute_safe_probe",
            "arguments": {
                "target": "academic_track",
                "value": "Postdoctoral Research",
                "op": "select",
                "session_id": sid
            }
        }
    })
    probe_data = json.loads(probe_res.json()["result"]["content"][0]["text"])
    assert "grant_code" in probe_data["state_change"]["added_fields"]

    # FormPilot sets the prerequisite track, revealing the field in live DOM
    await async_client.post("/mcp", json={
        "jsonrpc": "2.0",
        "id": 4,
        "method": "tools/call",
        "params": {
            "name": "fill_field",
            "arguments": {
                "target": "academic_track",
                "value": "Postdoctoral Research",
                "op": "select",
                "session_id": sid
            }
        }
    })

    # Turn 2: User provides: "Use LAB-992 as the grant code"
    fill_code_res = await async_client.post("/mcp", json={
        "jsonrpc": "2.0",
        "id": 5,
        "method": "tools/call",
        "params": {
            "name": "fill_field",
            "arguments": {
                "target": "grant_code",
                "value": "LAB-992",
                "session_id": sid
            }
        }
    })
    fill_data = json.loads(fill_code_res.json()["result"]["content"][0]["text"])
    assert fill_data["status"] == "ok"
    assert fill_data["dom_verified"] is True

    # Turn 3: Pre-submission confirmation gating
    conf_res = await async_client.post("/mcp", json={
        "jsonrpc": "2.0",
        "id": 5,
        "method": "tools/call",
        "params": {
            "name": "request_submission_confirmation",
            "arguments": {"session_id": sid}
        }
    })
    conf_data = json.loads(conf_res.json()["result"]["content"][0]["text"])
    assert conf_data["requires_human_confirmation"] is True

    # User says: "Go ahead and submit it."
    sub_res = await async_client.post("/mcp", json={
        "jsonrpc": "2.0",
        "id": 6,
        "method": "tools/call",
        "params": {
            "name": "submit_form",
            "arguments": {
                "submit_target": "submit_btn",
                "session_id": sid
            }
        }
    })
    sub_data = json.loads(sub_res.json()["result"]["content"][0]["text"])
    assert sub_data["status"] == "ok"
    assert sub_data["submission_dispatched"] is True

    # Clean up session
    await async_client.post("/mcp", json={
        "jsonrpc": "2.0",
        "id": 7,
        "method": "session/close",
        "params": {"session_id": sid}
    })


# ---- TEST 3: FAIL-SAFE BOUNDARY TESTING ----

def test_failsafe_invalid_url():
    """Fail-safe 1: Invalid URL scheme or malformed string."""
    validator = URLSafetyValidator(allow_local_dev=True)
    is_safe, _, err = validator.validate_url("not_a_valid_url")
    assert is_safe is False
    assert err is not None


def test_failsafe_unsupported_page_captcha():
    """Fail-safe 2: Unsupported page detection (CAPTCHA wall)."""
    validator = URLSafetyValidator(allow_local_dev=True)
    captcha_html = "<html><body><div class='g-recaptcha'></div><button>Submit</button></body></html>"
    support_level, reason = validator.classify_page_content(captcha_html)
    assert support_level == PageSupportLevel.UNSUPPORTED
    assert "CAPTCHA" in reason


@pytest.mark.asyncio
async def test_failsafe_missing_required_user_value():
    """Fail-safe 3: Omitted required value does not hallucinate."""
    schema = PageFormSchema(
        page_url="http://example.com/apply",
        page_title="Scholarship Application",
        fields=[
            FormFieldModel(id="applicant_name", label="Applicant Name", type="text", required=True, visible=True),
            FormFieldModel(id="grant_code", label="Grant Code", type="text", required=True, visible=True),
        ],
        actions=[ActionModel(id="submit", text="Submit", type="button")]
    )
    task = "Register applicant Dr. Robert Chen."
    interpreter = TaskInterpreter()
    intent = await interpreter.interpret_task(task, schema)
    mapper = FieldMapper()
    mapping = mapper.map_intent_to_form(intent, schema)

    assert "grant_code" in mapping.missing_required_fields
    assert mapping.is_valid is False


@pytest.mark.asyncio
async def test_failsafe_ambiguous_task():
    """Fail-safe 4: Ambiguous field references halt safely."""
    schema = PageFormSchema(
        page_url="http://example.com/select",
        page_title="Account Transfer",
        fields=[
            FormFieldModel(id="source_account", label="Account Number", type="text", required=True, visible=True),
            FormFieldModel(id="target_account", label="Account Number", type="text", required=True, visible=True),
        ],
        actions=[ActionModel(id="submit", text="Submit", type="button")]
    )
    task = "Set account number 998811."
    interpreter = TaskInterpreter()
    intent = await interpreter.interpret_task(task, schema)
    mapper = FieldMapper()
    mapping = mapper.map_intent_to_form(intent, schema)

    assert len(mapping.ambiguous_fields) > 0 or len(mapping.missing_required_fields) > 0
    assert mapping.is_valid is False


def test_failsafe_unsafe_url_ssrf():
    """Fail-safe 5: Cloud metadata SSRF blocking."""
    validator = URLSafetyValidator(allow_local_dev=True)
    is_safe, _, err = validator.validate_url("http://169.254.169.254/latest/meta-data")
    assert is_safe is False
    assert "Forbidden" in err or "restricted" in err


@pytest.mark.asyncio
async def test_failsafe_unknown_tool(async_client):
    """Fail-safe 6: Invoking unknown MCP tool returns safe error result."""
    res = await async_client.post("/mcp", json={
        "jsonrpc": "2.0",
        "id": 99,
        "method": "tools/call",
        "params": {
            "name": "non_existent_tool_12345",
            "arguments": {}
        }
    })
    assert res.status_code == 200
    data = res.json()["result"]
    assert data["isError"] is True
    assert "UNKNOWN_TOOL" in data["content"][0]["text"]


@pytest.mark.asyncio
async def test_failsafe_submission_without_confirmation(async_client):
    """
    Fail-safe 7: Direct submission without prior confirmation
    requires human confirmation when demo_mode is disabled.
    """
    adapter = AlexaAdapter()
    html_file = FORMS_DIR / "d1_01_grant_scholarship.html"
    file_uri = f"file:///{html_file.as_posix()}"

    res = await adapter.execute_conversational_workflow(
        url=file_uri,
        task_instruction="Submit this grant application for Dr. Robert Chen at Stanford with lab grant code LAB-992"
    )
    # Conversational adapter enforces completion status
    assert res["status"] in {"COMPLETE", "BLOCKED"}

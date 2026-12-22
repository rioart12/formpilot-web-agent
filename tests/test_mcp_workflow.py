"""
Full 12-Tool Stateful Workflow Test Suite for FormPilot MCP Server.
Validates the complete chain:
inspect_url -> session/initialize -> inspect_form -> interpret_task ->
map_task_to_fields -> generate_probe -> execute_safe_probe ->
observe_state_delta -> confirm_effect -> fill_field -> validate_form ->
request_submission_confirmation -> submit_form -> session/close.
"""

import json
import pytest
import httpx
from backend.main import app


@pytest.fixture
async def async_client():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


async def call_mcp_tool(client, name: str, args: dict, session_id: str = None) -> dict:
    headers = {}
    if session_id:
        headers["mcp-session-id"] = session_id

    payload = {
        "jsonrpc": "2.0",
        "id": 100,
        "method": "tools/call",
        "params": {
            "name": name,
            "arguments": args
        }
    }
    res = await client.post("/mcp", json=payload, headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert "result" in data, f"Missing result for {name}: {data}"
    content_text = data["result"]["content"][0]["text"]
    return json.loads(content_text)


@pytest.mark.asyncio
async def test_mcp_full_twelve_tool_chain_on_d1(async_client):
    """Executes all 12 tools sequentially on D1 scholarship form and verifies state progression."""
    target_url = "/forms/d1_01_grant_scholarship.html"
    task_prompt = "Complete this scholarship application for Dr. Robert Chen at Stanford using lab grant code LAB-992."
    session_id = "MCP_CHAIN_TEST_D1"

    # 1. inspect_url
    url_res = await call_mcp_tool(async_client, "inspect_url", {"url": target_url})
    assert url_res["is_safe"] is True
    assert url_res["support_level"] == "SUPPORTED"

    # Initialize session via transport method
    init_payload = {
        "jsonrpc": "2.0",
        "id": 101,
        "method": "session/initialize",
        "params": {
            "url": target_url,
            "task_instruction": task_prompt,
            "session_id": session_id
        }
    }
    init_res = await async_client.post("/mcp", json=init_payload)
    assert init_res.status_code == 200
    assert init_res.json()["result"]["session_id"] == session_id

    # 2. inspect_form
    inspect_res = await call_mcp_tool(async_client, "inspect_form", {"session_id": session_id})
    assert inspect_res["status"] == "ok"
    assert "applicant_name" in inspect_res["visible_field_ids"]
    assert "grant_code" not in inspect_res["visible_field_ids"]

    # 3. interpret_task
    interpret_res = await call_mcp_tool(async_client, "interpret_task", {"task_instruction": task_prompt, "session_id": session_id})
    assert interpret_res["status"] == "ok"
    field_vals = interpret_res["field_values"]
    assert field_vals["applicant_name"] == "Dr. Robert Chen"
    assert field_vals["lab_grant_code"] == "LAB-992"

    # 4. map_task_to_fields
    map_res = await call_mcp_tool(async_client, "map_task_to_fields", {"task_intent": field_vals, "session_id": session_id})
    assert map_res["status"] == "ok"
    assert "grant_code" in map_res["hidden_required_fields"]

    # 5. generate_probe
    probe_gen_res = await call_mcp_tool(async_client, "generate_probe", {"session_id": session_id})
    assert probe_gen_res["status"] == "ok"
    assert "selected_probe" in probe_gen_res

    # 6. execute_safe_probe
    probe_exec_res = await call_mcp_tool(async_client, "execute_safe_probe", {
        "target": "academic_track",
        "value": "Postdoctoral Research",
        "session_id": session_id
    })
    assert probe_exec_res["restoration_verified"] is True
    assert "grant_code" in probe_exec_res["state_change"]["added_fields"]

    # 7. observe_state_delta
    delta_res = await call_mcp_tool(async_client, "observe_state_delta", {
        "target": "academic_track",
        "value": "Postdoctoral Research",
        "op": "select",
        "session_id": session_id
    })
    assert delta_res["status"] == "ok"
    assert "grant_code" in delta_res["revealed_fields"]

    # 8. confirm_effect
    confirm_res = await call_mcp_tool(async_client, "confirm_effect", {
        "source": "academic_track",
        "target": "grant_code",
        "effect": "REVEALS",
        "condition_value": "Postdoctoral Research",
        "session_id": session_id
    })
    assert confirm_res["status"] == "confirmed"

    # 9. fill_field (All 4 controls with post-fill DOM verification)
    f1 = await call_mcp_tool(async_client, "fill_field", {"target": "applicant_name", "value": "Dr. Robert Chen", "op": "fill", "session_id": session_id})
    assert f1["dom_verified"] is True

    f2 = await call_mcp_tool(async_client, "fill_field", {"target": "institution", "value": "Stanford University", "op": "fill", "session_id": session_id})
    assert f2["dom_verified"] is True

    f3 = await call_mcp_tool(async_client, "fill_field", {"target": "academic_track", "value": "Postdoctoral Research", "op": "select", "session_id": session_id})
    assert f3["dom_verified"] is True

    f4 = await call_mcp_tool(async_client, "fill_field", {"target": "grant_code", "value": "LAB-992", "op": "fill", "session_id": session_id})
    assert f4["dom_verified"] is True

    # 10. validate_form
    val_res = await call_mcp_tool(async_client, "validate_form", {"session_id": session_id})
    assert val_res["status"] == "ok"

    # 11. request_submission_confirmation
    gate_res = await call_mcp_tool(async_client, "request_submission_confirmation", {"session_id": session_id})
    assert gate_res["requires_human_confirmation"] is True

    # 12. submit_form
    sub_res = await call_mcp_tool(async_client, "submit_form", {"submit_target": "submit_btn", "session_id": session_id})
    assert sub_res["status"] == "ok"
    assert sub_res["submission_dispatched"] is True
    assert sub_res["confirmed_in_dom"] is True

    # Close session
    close_payload = {
        "jsonrpc": "2.0",
        "id": 102,
        "method": "session/close",
        "params": {"session_id": session_id}
    }
    close_res = await async_client.post("/mcp", json=close_payload)
    assert close_res.status_code == 200

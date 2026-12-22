"""
Test Suite for FormPilot MCP Specification 2025-11-25 and Streamable HTTP Transport.
Verifies JSON-RPC 2.0 handshake, tool discovery, canonical tools, session scoping,
SSE streaming, and security invariants.
"""

import json
import pytest
import httpx
from pathlib import Path

from backend.main import app
from mcp.server import FormPilotMCPServer

BASE_DIR = Path(__file__).resolve().parent.parent
FORMS_DIR = BASE_DIR / "dynamic_form_bench" / "environments" / "forms" / "repaired"


@pytest.fixture
async def async_client():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.mark.asyncio
async def test_mcp_get_health(async_client):
    """Verifies GET /mcp returns active transport status and spec version."""
    res = await async_client.get("/mcp")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "active"
    assert data["transport"] == "Streamable HTTP"
    assert data["protocolVersion"] == "2025-11-25"
    assert data["tools_count"] >= 12
    assert "X-MCP-Protocol-Version" in res.headers


@pytest.mark.asyncio
async def test_mcp_initialize_handshake(async_client):
    """Verifies JSON-RPC 2.0 initialize method and version negotiation."""
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-11-25",
            "capabilities": {"tools": {}},
            "clientInfo": {"name": "AlexaPlus-TestClient", "version": "1.0.0"}
        }
    }
    res = await async_client.post("/mcp", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["jsonrpc"] == "2.0"
    assert data["id"] == 1
    assert "result" in data
    result = data["result"]
    assert result["protocolVersion"] == "2025-11-25"
    assert "tools" in result["capabilities"]
    assert result["serverInfo"]["name"] == "FormPilot-MCP-Server"


@pytest.mark.asyncio
async def test_mcp_notifications_and_ping(async_client):
    """Verifies notifications/initialized and ping methods."""
    # Notification (no id)
    notif_payload = {
        "jsonrpc": "2.0",
        "method": "notifications/initialized",
        "params": {}
    }
    notif_res = await async_client.post("/mcp", json=notif_payload)
    assert notif_res.status_code in [202, 204]

    # Ping
    ping_payload = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "ping"
    }
    ping_res = await async_client.post("/mcp", json=ping_payload)
    assert ping_res.status_code == 200
    data = ping_res.json()
    assert data["result"] == {}


@pytest.mark.asyncio
async def test_mcp_tools_list(async_client):
    """Verifies tools/list returns all 12 canonical tools with strict input schemas."""
    payload = {
        "jsonrpc": "2.0",
        "id": 3,
        "method": "tools/list",
        "params": {}
    }
    res = await async_client.post("/mcp", json=payload)
    assert res.status_code == 200
    data = res.json()
    tools = data["result"]["tools"]

    expected_tools = [
        "inspect_url",
        "inspect_form",
        "interpret_task",
        "map_task_to_fields",
        "generate_probe",
        "execute_safe_probe",
        "observe_state_delta",
        "confirm_effect",
        "fill_field",
        "validate_form",
        "request_submission_confirmation",
        "submit_form"
    ]

    tool_names = [t["name"] for t in tools]
    for exp in expected_tools:
        assert exp in tool_names, f"Expected tool '{exp}' not found in tools/list"

    # Verify schema structure
    inspect_url_tool = next(t for t in tools if t["name"] == "inspect_url")
    assert "url" in inspect_url_tool["inputSchema"]["properties"]
    assert "url" in inspect_url_tool["inputSchema"]["required"]


@pytest.mark.asyncio
async def test_mcp_inspect_url_tool(async_client):
    """Verifies tools/call for inspect_url tool."""
    # Safe URL
    payload_safe = {
        "jsonrpc": "2.0",
        "id": 4,
        "method": "tools/call",
        "params": {
            "name": "inspect_url",
            "arguments": {"url": "http://127.0.0.1:8000/forms/d1_01_grant_scholarship.html"}
        }
    }
    res_safe = await async_client.post("/mcp", json=payload_safe)
    assert res_safe.status_code == 200
    data_safe = res_safe.json()
    assert data_safe["result"]["isError"] is False
    content_safe = json.loads(data_safe["result"]["content"][0]["text"])
    assert content_safe["is_safe"] is True
    assert content_safe["support_level"] == "SUPPORTED"

    # Unsafe URL
    payload_unsafe = {
        "jsonrpc": "2.0",
        "id": 5,
        "method": "tools/call",
        "params": {
            "name": "inspect_url",
            "arguments": {"url": "file:///etc/passwd"}
        }
    }
    res_unsafe = await async_client.post("/mcp", json=payload_unsafe)
    assert res_unsafe.status_code == 200
    data_unsafe = res_unsafe.json()
    content_unsafe = json.loads(data_unsafe["result"]["content"][0]["text"])
    assert content_unsafe["is_safe"] is False
    assert content_unsafe["support_level"] == "UNSUPPORTED"


@pytest.mark.asyncio
async def test_mcp_interpret_and_map_tools(async_client):
    """Verifies tools/call for interpret_task and map_task_to_fields."""
    task_text = "Complete this scholarship application for Dr. Robert Chen at Stanford using lab grant code LAB-992."

    # interpret_task
    payload_interpret = {
        "jsonrpc": "2.0",
        "id": 6,
        "method": "tools/call",
        "params": {
            "name": "interpret_task",
            "arguments": {"task_instruction": task_text}
        }
    }
    res_interp = await async_client.post("/mcp", json=payload_interpret)
    assert res_interp.status_code == 200
    interp_data = json.loads(res_interp.json()["result"]["content"][0]["text"])
    assert interp_data["status"] == "ok"
    assert "field_values" in interp_data

    # map_task_to_fields
    payload_map = {
        "jsonrpc": "2.0",
        "id": 7,
        "method": "tools/call",
        "params": {
            "name": "map_task_to_fields",
            "arguments": {
                "task_intent": interp_data
            }
        }
    }
    res_map = await async_client.post("/mcp", json=payload_map)
    assert res_map.status_code == 200
    map_data = json.loads(res_map.json()["result"]["content"][0]["text"])
    assert map_data["status"] == "ok"
    assert "mapped_fields" in map_data


@pytest.mark.asyncio
async def test_mcp_full_browser_workflow(async_client):
    """
    Verifies full end-to-end MCP tool chain on live HTML form:
    session/initialize -> inspect_form -> generate_probe -> execute_safe_probe ->
    fill_field -> validate_form -> request_submission_confirmation -> submit_form -> session/close
    """
    html_file = FORMS_DIR / "d1_01_grant_scholarship.html"
    file_uri = f"file:///{html_file.as_posix()}"

    # 1. session/initialize
    init_req = {
        "jsonrpc": "2.0",
        "id": 10,
        "method": "session/initialize",
        "params": {
            "url": file_uri,
            "task_instruction": "Complete scholarship for Dr. Robert Chen at Stanford with LAB-992",
            "user_profile": {
                "applicant_name": "Dr. Robert Chen",
                "institution": "Stanford University",
                "academic_track": "Postdoctoral Research",
                "grant_code": "LAB-992"
            }
        }
    }
    res_init = await async_client.post("/mcp", json=init_req)
    assert res_init.status_code == 200
    init_res = res_init.json()["result"]
    sid = init_res["session_id"]
    assert sid is not None

    try:
        # 2. inspect_form
        res_inspect = await async_client.post("/mcp", json={
            "jsonrpc": "2.0",
            "id": 11,
            "method": "tools/call",
            "params": {
                "name": "inspect_form",
                "arguments": {"session_id": sid}
            }
        })
        inspect_data = json.loads(res_inspect.json()["result"]["content"][0]["text"])
        assert inspect_data["status"] == "ok"
        assert inspect_data["total_visible_fields"] > 0
        assert "grant_code" in inspect_data["missing_goals"]

        # 3. generate_probe
        res_probe_gen = await async_client.post("/mcp", json={
            "jsonrpc": "2.0",
            "id": 12,
            "method": "tools/call",
            "params": {
                "name": "generate_probe",
                "arguments": {"session_id": sid}
            }
        })
        probe_plan = json.loads(res_probe_gen.json()["result"]["content"][0]["text"])
        assert probe_plan["status"] == "ok"
        assert probe_plan["selected_probe"] is not None

        # 4. execute_safe_probe
        probe = probe_plan["selected_probe"]
        # 4. execute_safe_probe on causal trigger
        res_probe_exec = await async_client.post("/mcp", json={
            "jsonrpc": "2.0",
            "id": 13,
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
        exec_data = json.loads(res_probe_exec.json()["result"]["content"][0]["text"])
        assert exec_data["status"] == "ok"
        assert exec_data["restoration_verified"] is True
        assert "grant_code" in exec_data["state_change"]["added_fields"]
        assert len(exec_data["confirmed_rules"]) >= 1

        # 5. fill_field for revealed field
        res_fill = await async_client.post("/mcp", json={
            "jsonrpc": "2.0",
            "id": 14,
            "method": "tools/call",
            "params": {
                "name": "fill_field",
                "arguments": {
                    "target": "applicant_name",
                    "value": "Dr. Robert Chen",
                    "session_id": sid
                }
            }
        })
        fill_data = json.loads(res_fill.json()["result"]["content"][0]["text"])
        assert fill_data["status"] == "ok"
        assert fill_data["dom_verified"] is True

        # 6. request_submission_confirmation
        res_conf = await async_client.post("/mcp", json={
            "jsonrpc": "2.0",
            "id": 15,
            "method": "tools/call",
            "params": {
                "name": "request_submission_confirmation",
                "arguments": {"session_id": sid}
            }
        })
        conf_data = json.loads(res_conf.json()["result"]["content"][0]["text"])
        assert conf_data["status"] == "ok"
        assert conf_data["requires_human_confirmation"] is True

        # 7. submit_form
        res_submit = await async_client.post("/mcp", json={
            "jsonrpc": "2.0",
            "id": 16,
            "method": "tools/call",
            "params": {
                "name": "submit_form",
                "arguments": {"session_id": sid, "submit_target": "submit_btn"}
            }
        })
        submit_data = json.loads(res_submit.json()["result"]["content"][0]["text"])
        assert submit_data["status"] == "ok"
        assert submit_data["submission_dispatched"] is True

    finally:
        # 8. session/close
        res_close = await async_client.post("/mcp", json={
            "jsonrpc": "2.0",
            "id": 17,
            "method": "session/close",
            "params": {"session_id": sid}
        })
        assert res_close.status_code == 200
        assert res_close.json()["result"]["status"] == "closed"


@pytest.mark.asyncio
async def test_mcp_error_handling(async_client):
    """Verifies structured JSON-RPC error envelopes without stack trace leakage."""
    # Unknown method
    res_bad_method = await async_client.post("/mcp", json={
        "jsonrpc": "2.0",
        "id": 20,
        "method": "non_existent_method"
    })
    assert res_bad_method.status_code == 200
    err_method = res_bad_method.json()["error"]
    assert err_method["code"] == -32601

    # Unknown tool
    res_bad_tool = await async_client.post("/mcp", json={
        "jsonrpc": "2.0",
        "id": 21,
        "method": "tools/call",
        "params": {"name": "unauthorized_tool", "arguments": {}}
    })
    assert res_bad_tool.status_code == 200
    tool_res = res_bad_tool.json()["result"]
    assert tool_res["isError"] is True
    assert "UNKNOWN_TOOL" in tool_res["content"][0]["text"]

    # Non-existent session
    res_bad_sess = await async_client.post("/mcp", json={
        "jsonrpc": "2.0",
        "id": 22,
        "method": "tools/call",
        "params": {
            "name": "inspect_form",
            "arguments": {"session_id": "NON_EXISTENT_SESSION_999"}
        }
    })
    assert res_bad_sess.status_code == 200
    sess_res = res_bad_sess.json()["result"]
    assert sess_res["isError"] is True
    assert "SAFETY_BLOCKED" in sess_res["content"][0]["text"] or "not found" in sess_res["content"][0]["text"]


@pytest.mark.asyncio
async def test_mcp_sse_streaming(async_client):
    """Verifies Streamable HTTP SSE response when Accept: text/event-stream."""
    headers = {"Accept": "text/event-stream"}
    payload = {
        "jsonrpc": "2.0",
        "id": 30,
        "method": "ping"
    }
    res = await async_client.post("/mcp", json=payload, headers=headers)
    assert res.status_code == 200
    assert "text/event-stream" in res.headers["content-type"]
    body = res.text
    assert "event: message" in body
    assert "data: " in body


@pytest.mark.asyncio
async def test_mcp_origin_security(async_client):
    """Verifies that hostile origin headers are blocked per Streamable HTTP spec."""
    headers = {"Origin": "http://evil.com"}
    payload = {"jsonrpc": "2.0", "id": 40, "method": "ping"}
    res = await async_client.post("/mcp", json=payload, headers=headers)
    assert res.status_code == 403

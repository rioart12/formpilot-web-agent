"""
Verification script for Phase 15B: FormPilot MCP Endpoint & Protocol Conformance.
Tests /api/health, /mcp Streamable HTTP, JSON-RPC 2.0 initialize, tools/list,
and tools/call against the running server.
"""

import json
import urllib.request
import urllib.error
import sys

BASE_URL = "http://127.0.0.1:8000"

def log(msg):
    print(f"[VERIFY] {msg}")

def test_health():
    url = f"{BASE_URL}/api/health"
    with urllib.request.urlopen(url) as resp:
        data = json.loads(resp.read().decode())
        assert resp.status == 200
        assert data["status"] == "healthy"
        assert data["mcp_transport"] == "Streamable HTTP (Spec 2025-11-25)"
        log("1. /api/health OK: " + json.dumps(data))

def test_get_mcp():
    url = f"{BASE_URL}/mcp"
    with urllib.request.urlopen(url) as resp:
        data = json.loads(resp.read().decode())
        assert resp.status == 200
        assert data["status"] == "active"
        assert data["transport"] == "Streamable HTTP"
        assert data["protocolVersion"] == "2025-11-25"
        assert data["tools_count"] >= 12
        assert resp.headers.get("X-MCP-Protocol-Version") == "2025-11-25"
        log("2. GET /mcp Streamable HTTP Status OK: " + json.dumps(data))

def post_mcp(payload, expected_status=200):
    url = f"{BASE_URL}/mcp"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    try:
        with urllib.request.urlopen(req) as resp:
            status = resp.status
            body = resp.read().decode()
            data = json.loads(body) if body.strip() else {}
            return status, data
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        data = json.loads(body) if body.strip() else {}
        return e.code, data

def test_initialize():
    payload = {
        "jsonrpc": "2.0",
        "id": "init_1",
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-11-25",
            "capabilities": {"tools": {}},
            "clientInfo": {"name": "AlexaPlus-TestClient", "version": "1.0.0"}
        }
    }
    status, data = post_mcp(payload)
    assert status == 200
    assert data.get("jsonrpc") == "2.0"
    assert data.get("id") == "init_1"
    res = data.get("result", {})
    assert res.get("protocolVersion") == "2025-11-25"
    assert "tools" in res.get("capabilities", {})
    assert res.get("serverInfo", {}).get("name") == "FormPilot-MCP-Server"
    log("3. POST /mcp initialize handshake OK: negotiatedVersion=" + res.get("protocolVersion"))

def test_notification():
    payload = {
        "jsonrpc": "2.0",
        "method": "notifications/initialized",
        "params": {}
    }
    status, data = post_mcp(payload)
    assert status == 202
    log("4. POST /mcp notifications/initialized OK: HTTP 202 Accepted")

def test_tools_list():
    payload = {
        "jsonrpc": "2.0",
        "id": "tools_list_1",
        "method": "tools/list",
        "params": {}
    }
    status, data = post_mcp(payload)
    assert status == 200
    assert data.get("jsonrpc") == "2.0"
    tools = data.get("result", {}).get("tools", [])
    tool_names = [t["name"] for t in tools]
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
    assert len(tools) == 12, f"Expected 12 canonical tools, got {len(tools)}"
    for exp in expected_tools:
        assert exp in tool_names, f"Missing tool: {exp}"
    log(f"5. POST /mcp tools/list OK: {len(tools)} canonical tools discovered: {tool_names}")
    return tool_names

def test_tool_call_inspect_url():
    payload = {
        "jsonrpc": "2.0",
        "id": "call_1",
        "method": "tools/call",
        "params": {
            "name": "inspect_url",
            "arguments": {
                "url": "http://127.0.0.1:8000/forms/d1_01_grant_scholarship.html"
            }
        }
    }
    status, data = post_mcp(payload)
    assert status == 200
    assert data.get("jsonrpc") == "2.0"
    res = data.get("result", {})
    assert res.get("isError") is not True
    content = res.get("content", [])
    assert len(content) > 0
    text_data = json.loads(content[0]["text"])
    assert text_data["is_safe"] is True
    assert text_data["support_level"] == "SUPPORTED"
    log("6. POST /mcp tools/call inspect_url OK: is_safe=True, support_level=SUPPORTED")

def test_error_handling():
    # Unknown method
    status, data = post_mcp({"jsonrpc": "2.0", "id": "err_1", "method": "nonexistent_method"})
    assert "error" in data
    assert data["error"]["code"] == -32601
    log("7. Error Handling (Method Not Found) OK: code=" + str(data["error"]["code"]))

    # Unknown tool (MCP CallToolResult with isError=True)
    status, data = post_mcp({
        "jsonrpc": "2.0",
        "id": "err_2",
        "method": "tools/call",
        "params": {"name": "fake_tool", "arguments": {}}
    })
    assert status == 200
    assert data["result"]["isError"] is True
    assert "UNKNOWN_TOOL" in data["result"]["content"][0]["text"]
    log("8. Error Handling (Unknown Tool) OK: isError=True, UNKNOWN_TOOL")

if __name__ == "__main__":
    try:
        test_health()
        test_get_mcp()
        test_initialize()
        test_notification()
        test_tools_list()
        test_tool_call_inspect_url()
        test_error_handling()
        print("\n[SUCCESS] Phase 15B MCP Endpoint Verification Complete: All checks passed.")
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"\n[FAILURE] {e}", file=sys.stderr)
        sys.exit(1)

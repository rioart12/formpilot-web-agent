"""
Automated Protocol Conformance Test Suite for FormPilot MCP Server.
Validates JSON-RPC 2.0 validity, protocol handshake, tools/list discovery,
error structures, header mirroring, and notification handling per Spec 2025-11-25.
"""

import pytest
import httpx
from backend.main import app


@pytest.fixture
async def async_client():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


@pytest.mark.asyncio
async def test_protocol_invalid_json_payload(async_client):
    """Server must reject non-JSON payloads with JSON-RPC Parse Error (-32700)."""
    res = await async_client.post("/mcp", content="invalid json {{{", headers={"Content-Type": "application/json"})
    assert res.status_code == 400
    data = res.json()
    assert data["jsonrpc"] == "2.0"
    assert data["error"]["code"] == -32700
    assert "Invalid JSON" in data["error"]["message"]


@pytest.mark.asyncio
async def test_protocol_invalid_jsonrpc_version(async_client):
    """Server must reject payloads without jsonrpc: '2.0' with Invalid Request (-32600)."""
    payload = {"jsonrpc": "1.0", "id": 1, "method": "ping"}
    res = await async_client.post("/mcp", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["error"]["code"] == -32600
    assert "Only JSON-RPC 2.0 is supported" in data["error"]["message"]


@pytest.mark.asyncio
async def test_protocol_missing_method(async_client):
    """Server must reject requests missing 'method' with Invalid Request (-32600)."""
    payload = {"jsonrpc": "2.0", "id": 2, "params": {}}
    res = await async_client.post("/mcp", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["error"]["code"] == -32600
    assert "Missing or invalid 'method'" in data["error"]["message"]


@pytest.mark.asyncio
async def test_protocol_unknown_method(async_client):
    """Server must return Method Not Found (-32601) for unknown methods."""
    payload = {"jsonrpc": "2.0", "id": 3, "method": "unsupported/method_xyz"}
    res = await async_client.post("/mcp", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["error"]["code"] == -32601
    assert "not found" in data["error"]["message"]


@pytest.mark.asyncio
async def test_protocol_initialize_handshake_and_headers(async_client):
    """Validates initialize method, protocol negotiation, and required response headers."""
    payload = {
        "jsonrpc": "2.0",
        "id": 10,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-11-25",
            "capabilities": {},
            "clientInfo": {"name": "test-client", "version": "1.0.0"}
        }
    }
    res = await async_client.post("/mcp", json=payload)
    assert res.status_code == 200
    assert res.headers.get("mcp-protocol-version") == "2025-11-25"
    assert res.headers.get("x-mcp-protocol-version") == "2025-11-25"
    assert res.headers.get("x-mcp-server") == "FormPilot-MCP-Server"

    data = res.json()
    assert data["jsonrpc"] == "2.0"
    assert data["id"] == 10
    result = data["result"]
    assert result["protocolVersion"] == "2025-11-25"
    assert "tools" in result["capabilities"]
    assert result["serverInfo"]["name"] == "FormPilot-MCP-Server"


@pytest.mark.asyncio
async def test_protocol_notification_initialized_returns_202(async_client):
    """Notifications without 'id' must return HTTP 202 Accepted per MCP client expectations."""
    payload = {
        "jsonrpc": "2.0",
        "method": "notifications/initialized",
        "params": {}
    }
    res = await async_client.post("/mcp", json=payload)
    assert res.status_code == 202
    assert res.headers.get("mcp-protocol-version") == "2025-11-25"


@pytest.mark.asyncio
async def test_protocol_ping_liveness(async_client):
    """Ping method returns empty object."""
    payload = {"jsonrpc": "2.0", "id": 20, "method": "ping"}
    res = await async_client.post("/mcp", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["result"] == {}


@pytest.mark.asyncio
async def test_protocol_tools_list_schema_completeness(async_client):
    """tools/list must return all 12 canonical tools with non-empty descriptions and schemas."""
    payload = {"jsonrpc": "2.0", "id": 30, "method": "tools/list", "params": {}}
    res = await async_client.post("/mcp", json=payload)
    assert res.status_code == 200
    tools = res.json()["result"]["tools"]
    assert len(tools) == 12

    tool_names = {t["name"] for t in tools}
    expected = {
        "inspect_url", "inspect_form", "interpret_task", "map_task_to_fields",
        "generate_probe", "execute_safe_probe", "observe_state_delta", "confirm_effect",
        "fill_field", "validate_form", "request_submission_confirmation", "submit_form"
    }
    assert expected.issubset(tool_names)

    for t in tools:
        assert "description" in t and len(t["description"]) > 10
        assert "inputSchema" in t
        assert t["inputSchema"]["type"] == "object"
        assert "properties" in t["inputSchema"]


@pytest.mark.asyncio
async def test_protocol_tool_call_invalid_arguments(async_client):
    """Missing tool arguments return structured application error without crashing server."""
    payload = {
        "jsonrpc": "2.0",
        "id": 40,
        "method": "tools/call",
        "params": {
            "name": "inspect_url",
            "arguments": {}
        }
    }
    res = await async_client.post("/mcp", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["result"]["isError"] is True
    assert "content" in data["result"]

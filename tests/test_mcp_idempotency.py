"""
Idempotency Test Suite for FormPilot MCP Server.
Validates that repeated calls to safe read tools (inspect_form, validate_form)
do not corrupt session state, mutate DOM unnecessarily, or alter findings.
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


async def call_tool(client, name: str, args: dict, session_id: str) -> dict:
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": name,
            "arguments": args
        }
    }
    res = await client.post("/mcp", json=payload, headers={"mcp-session-id": session_id})
    assert res.status_code == 200
    data = res.json()
    return json.loads(data["result"]["content"][0]["text"])


@pytest.mark.asyncio
async def test_inspect_form_idempotency(async_client):
    """Repeated calls to inspect_form yield consistent structure without state drift."""
    session_id = "MCP_IDEMP_TEST_01"
    init_res = await async_client.post("/mcp", json={
        "jsonrpc": "2.0",
        "id": 10,
        "method": "session/initialize",
        "params": {"url": "/forms/d1_01_grant_scholarship.html", "session_id": session_id}
    })
    assert init_res.status_code == 200

    results = []
    for _ in range(3):
        res = await call_tool(async_client, "inspect_form", {"session_id": session_id}, session_id)
        results.append(res["visible_field_ids"])

    # All three runs must yield identical visible fields
    assert results[0] == results[1] == results[2]

    await async_client.post("/mcp", json={"jsonrpc": "2.0", "id": 11, "method": "session/close", "params": {"session_id": session_id}})


@pytest.mark.asyncio
async def test_validate_form_idempotency(async_client):
    """Repeated calls to validate_form yield consistent satisfaction status without mutating DOM."""
    session_id = "MCP_IDEMP_TEST_02"
    init_res = await async_client.post("/mcp", json={
        "jsonrpc": "2.0",
        "id": 20,
        "method": "session/initialize",
        "params": {"url": "/forms/d1_01_grant_scholarship.html", "session_id": session_id}
    })
    assert init_res.status_code == 200

    results = []
    for _ in range(3):
        res = await call_tool(async_client, "validate_form", {"session_id": session_id}, session_id)
        results.append(res["status"])

    assert results[0] == results[1] == results[2] == "ok"

    await async_client.post("/mcp", json={"jsonrpc": "2.0", "id": 21, "method": "session/close", "params": {"session_id": session_id}})

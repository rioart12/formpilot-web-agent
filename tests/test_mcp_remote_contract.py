"""
Remote Contract & Security Test Suite for FormPilot MCP Server.
Validates Origin security boundaries, reverse proxy header contracts,
remote tunnel headers, and the explicit GET vs POST functional distinction.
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
async def test_remote_origin_security_blocking(async_client):
    """Validates that untrusted cross-origin requests are blocked with HTTP 403."""
    payload = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
    res = await async_client.post("/mcp", json=payload, headers={"Origin": "https://malicious-attacker.evil.com"})
    assert res.status_code == 403
    assert "Forbidden origin" in res.text


@pytest.mark.asyncio
async def test_remote_origin_security_allowing_local_and_tunnels(async_client):
    """Legitimate local and tunneled origins are accepted."""
    payload = {"jsonrpc": "2.0", "id": 2, "method": "ping"}
    res = await async_client.post("/mcp", json=payload, headers={"Origin": "http://127.0.0.1:8000"})
    assert res.status_code == 200
    assert res.json()["result"] == {}


@pytest.mark.asyncio
async def test_remote_forwarded_headers_contract(async_client):
    """Server gracefully accepts standard HTTPS reverse proxy headers."""
    payload = {
        "jsonrpc": "2.0",
        "id": 3,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-11-25",
            "capabilities": {},
            "clientInfo": {"name": "remote-alexa-proxy", "version": "1.0.0"}
        }
    }
    proxy_headers = {
        "X-Forwarded-Proto": "https",
        "X-Forwarded-For": "203.0.113.195",
        "Host": "formpilot.tunnel.example.com",
    }
    res = await async_client.post("/mcp", json=payload, headers=proxy_headers)
    assert res.status_code == 200
    assert res.headers.get("mcp-protocol-version") == "2025-11-25"
    assert res.json()["result"]["serverInfo"]["name"] == "FormPilot-MCP-Server"


@pytest.mark.asyncio
async def test_remote_get_endpoint_informational_distinction(async_client):
    """
    GET /mcp must return informational metadata with explicit notice
    that message exchange operates via POST /mcp.
    """
    res = await async_client.get("/mcp")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "active"
    assert "POST /mcp" in data["note"]
    assert data["protocolVersion"] == "2025-11-25"
    assert data["tools_count"] == 12


@pytest.mark.asyncio
async def test_remote_session_header_binding(async_client):
    """Server binds and mirrors mcp-session-id header across requests."""
    session_id = "MCP_REMOTE_TEST_77a"
    payload = {
        "jsonrpc": "2.0",
        "id": 4,
        "method": "ping"
    }
    res = await async_client.post("/mcp", json=payload, headers={"mcp-session-id": session_id})
    assert res.status_code == 200
    assert res.headers.get("mcp-session-id") == session_id

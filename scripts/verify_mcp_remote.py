"""
Verification script for Phase 15C: Public HTTPS Deployment.
Tests remote reachability, TLS, /mcp Streamable HTTP, initialize, tools/list,
and tools/call over the public HTTPS Cloudflare Tunnel.
"""

import json
import urllib.request
import urllib.error
import sys

PUBLIC_BASE_URL = "https://mothers-greensboro-next-frequently.trycloudflare.com"

def log(msg):
    print(f"[REMOTE VERIFY] {msg}")

def test_remote_health():
    url = f"{PUBLIC_BASE_URL}/api/health"
    with urllib.request.urlopen(url) as resp:
        data = json.loads(resp.read().decode())
        assert resp.status == 200
        assert data["status"] == "healthy"
        log("1. Remote HTTPS /api/health OK: " + json.dumps(data))

def test_remote_get_mcp():
    url = f"{PUBLIC_BASE_URL}/mcp"
    with urllib.request.urlopen(url) as resp:
        data = json.loads(resp.read().decode())
        assert resp.status == 200
        assert data["status"] == "active"
        assert data["transport"] == "Streamable HTTP"
        assert data["protocolVersion"] == "2025-11-25"
        assert data["tools_count"] == 12
        assert resp.headers.get("X-MCP-Protocol-Version") == "2025-11-25"
        log("2. Remote GET /mcp Streamable HTTP Status OK: " + json.dumps(data))

def post_remote_mcp(payload):
    url = f"{PUBLIC_BASE_URL}/mcp"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "User-Agent": "AlexaPlus-RemoteVerification/1.0"
        },
        method="POST"
    )
    with urllib.request.urlopen(req) as resp:
        body = resp.read().decode()
        return resp.status, json.loads(body) if body.strip() else {}

def test_remote_initialize():
    payload = {
        "jsonrpc": "2.0",
        "id": "rem_init_1",
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-11-25",
            "capabilities": {"tools": {}},
            "clientInfo": {"name": "AlexaPlus-RemoteClient", "version": "1.0.0"}
        }
    }
    status, data = post_remote_mcp(payload)
    assert status == 200
    assert data.get("jsonrpc") == "2.0"
    res = data.get("result", {})
    assert res.get("protocolVersion") == "2025-11-25"
    assert res.get("serverInfo", {}).get("name") == "FormPilot-MCP-Server"
    log("3. Remote POST /mcp initialize OK: negotiatedVersion=" + res.get("protocolVersion"))

def test_remote_tools_list():
    payload = {
        "jsonrpc": "2.0",
        "id": "rem_tools_1",
        "method": "tools/list",
        "params": {}
    }
    status, data = post_remote_mcp(payload)
    assert status == 200
    tools = data.get("result", {}).get("tools", [])
    assert len(tools) == 12
    tool_names = [t["name"] for t in tools]
    log(f"4. Remote POST /mcp tools/list OK: {len(tools)} tools discovered over public HTTPS")
    return tool_names

def test_remote_tools_call():
    payload = {
        "jsonrpc": "2.0",
        "id": "rem_call_1",
        "method": "tools/call",
        "params": {
            "name": "inspect_url",
            "arguments": {
                "url": "https://example.com/form"
            }
        }
    }
    status, data = post_remote_mcp(payload)
    assert status == 200
    res = data.get("result", {})
    assert res.get("isError") is not True
    content = res.get("content", [])
    assert len(content) > 0
    text_data = json.loads(content[0]["text"])
    assert text_data["is_safe"] is True
    assert text_data["support_level"] == "SUPPORTED"
    log("5. Remote POST /mcp tools/call inspect_url OK: executed over public HTTPS without localhost dependencies")

if __name__ == "__main__":
    try:
        test_remote_health()
        test_remote_get_mcp()
        test_remote_initialize()
        test_remote_tools_list()
        test_remote_tools_call()
        print(f"\n[SUCCESS] Phase 15C Public HTTPS Deployment Verified: {PUBLIC_BASE_URL}/mcp is live.")
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(f"\n[FAILURE] {e}", file=sys.stderr)
        sys.exit(1)

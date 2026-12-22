# Forensic Protocol Conformance Audit: FormPilot Streamable HTTP MCP Server

Date: 2026-09-21
Auditor: FormPilot Forensic Protocol Verification Agent
Target: `mcp/server.py`, `mcp/streamable_http.py`, `backend/main.py`
Protocol Baseline: Model Context Protocol (MCP) Specification 2025-11-25

---

## 1. Executive Summary

This audit evaluates FormPilot's Model Context Protocol (MCP) server against the official specification released on 2025-11-25.

The primary transport under audit is Streamable HTTP, mounted at `/mcp`. This audit investigates transport mechanics, JSON-RPC 2.0 message parsing, streaming modes, header mirroring, session binding, and the specific role of HTTP GET versus HTTP POST.

---

## 2. Detailed Technical Audit

### A. Protocol Specification Version
* Finding: The server declares and negotiates protocol revision `2025-11-25`.
* Evidence:
  * In `mcp/server.py`, `FormPilotMCPServer.PROTOCOL_VERSION = "2025-11-25"`.
  * During the `initialize` handshake, the server reports `"protocolVersion": "2025-11-25"` and mirrors `"negotiatedVersion"` back to the client.
  * Both `mcp-protocol-version: 2025-11-25` and `X-MCP-Protocol-Version: 2025-11-25` are returned on HTTP headers.
* Verdict: COMPLIANT with MCP specification 2025-11-25.

### B. Transport Architecture: Genuinely Streamable HTTP
* Finding: FormPilot implements a unified single-endpoint Streamable HTTP transport at `/mcp`.
* Background on Protocol Evolution:
  * Deprecated HTTP+SSE transport (2024-11-05): Required two distinct endpoints: a GET `/sse` endpoint returning an endpoint URI event, and a separate POST `/message?sessionId=...` endpoint for client messages.
  * Streamable HTTP transport (2025-11-25): Unifies all JSON-RPC 2.0 communication onto a single HTTP endpoint (`/mcp`).
* Architecture in FormPilot:
  * All JSON-RPC client messages are sent directly via HTTP POST to `/mcp`.
  * Responses are delivered either synchronously as `application/json` or as Server-Sent Events streams (`text/event-stream`) based on client negotiation.
* Verdict: GENUINE Streamable HTTP transport. No legacy dual-endpoint routing is required.

### C. Request Handling over HTTP POST
* Finding: The server accepts and parses standard JSON-RPC 2.0 requests over HTTP POST.
* Handled Operations:
  * `initialize`: Returns server capabilities, info, and protocol version.
  * `notifications/initialized`: Acknowledges client readiness.
  * `ping`: Liveness check returning empty result.
  * `tools/list`: Returns JSON schemas for all 12 canonical product tools.
  * `tools/call`: Dispatches tool invocations within isolated execution contexts.
  * Batching: Accepts JSON arrays of JSON-RPC requests and returns matching batched responses.
* Verdict: COMPLIANT.

### D. Response Modes: JSON and SSE
* Finding: The server supports both non-streaming and streaming responses:
  1. Non-streaming (`Accept: application/json` or default): Returns direct `application/json` payload with status 200 OK.
  2. Streaming (`Accept: text/event-stream`): Encapsulates JSON-RPC results inside `event: message\ndata: <json>\n\n` SSE frames.
  3. Notifications: Returns HTTP 202 Accepted without a body, which adheres directly to official MCP client expectations.
* Verdict: COMPLIANT.

### E. GET Behavior and Health Check Distinction
* CRITICAL DISTINCTION:
  * The user directive explicitly forbids treating `GET /mcp = 200` as proof of MCP transport compliance.
  * In the MCP Streamable HTTP specification:
    * Standard message exchange occurs exclusively over HTTP POST.
    * An HTTP GET to the endpoint with `Accept: text/event-stream` is used by clients to establish an optional server-to-client notification stream.
    * If a server does not offer a standalone SSE stream on GET, official MCP clients expect HTTP 405 Method Not Allowed (which the official SDK handles gracefully without error).
  * FormPilot Implementation Details:
    * When `GET /mcp` receives `Accept: text/event-stream`, it establishes an SSE connection yielding an initial ping and periodic keepalive comments.
    * When `GET /mcp` receives standard browser navigation or `Accept: application/json`, it returns an informational health payload:
      ```json
      {
        "status": "active",
        "transport": "Streamable HTTP (Spec 2025-11-25)",
        "protocolVersion": "2025-11-25",
        "server": "FormPilot-MCP-Server",
        "tools_count": 12,
        "active_sessions": 0,
        "note": "Informational status endpoint. Standard MCP JSON-RPC message exchange uses POST /mcp."
      }
      ```
  * Audit Declaration:
    This informational JSON response is an application-level operational convenience for monitoring tools and humans. It is NOT advertised as the MCP protocol transport itself. The true MCP protocol transport operates via POST `/mcp`.
* Verdict: DOCUMENTED AND COMPLIANT.

### F. Protocol Headers
* Finding: The server mirrors protocol metadata in HTTP headers:
  * `mcp-protocol-version`: `2025-11-25`
  * `X-MCP-Protocol-Version`: `2025-11-25`
  * `X-MCP-Server`: `FormPilot-MCP-Server`
  * `mcp-session-id`: Contains the active session identifier when bound to an execution context.
  * `Content-Type`: Set to `application/json` or `text/event-stream`.
* Verdict: COMPLIANT with specification header requirements.

### G. JSON-RPC 2.0 Compliance
* Protocol Version Check: Rejects requests missing `"jsonrpc": "2.0"` with code `-32600` (Invalid Request).
* Request ID Mirroring: Preserves integer and string IDs identically between request and response.
* Success Result Structure:
  * Tools return standard MCP tool content:
    ```json
    {
      "jsonrpc": "2.0",
      "id": 1,
      "result": {
        "content": [{"type": "text", "text": "..."}],
        "isError": false
      }
    }
    ```
* Error Structure:
  * Standard JSON-RPC errors (parse error, invalid method, missing parameter) use standard codes (`-32700`, `-32601`, `-32602`, `-32603`).
  * Application-level tool errors return `isError: true` with structured JSON diagnostic content.
  * Zero sensitive tracebacks, filesystem paths, or credentials are exposed in error responses.
* Verdict: COMPLIANT.

---

## 3. Conformance Summary Table

| Requirement Area | Specification Target | FormPilot Implementation | Conformance Status |
| :--- | :--- | :--- | :--- |
| Protocol Version | 2025-11-25 | 2025-11-25 negotiated | **PASS** |
| Transport Type | Streamable HTTP | Unified `/mcp` endpoint | **PASS** |
| Message Exchange | HTTP POST | Full JSON-RPC 2.0 dispatcher | **PASS** |
| Streaming Support | Server-Sent Events | `text/event-stream` generator | **PASS** |
| Notification Handling | No body response | HTTP 202 Accepted | **PASS** |
| Session Tracking | `mcp-session-id` | Header and parameter binding | **PASS** |
| Health Check Clarity | Separate from transport | Distinct informational JSON | **PASS** |
| Error Hygiene | Safe JSON-RPC errors | Sanitized error payloads | **PASS** |

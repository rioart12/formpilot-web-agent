# Model Context Protocol (MCP) Protocol Conformance Specification

Version: 2025-11-25
System: FormPilot Autonomous Dynamic Web Form Agent
Transport: Streamable HTTP (`/mcp`)

---

## 1. Overview

FormPilot implements a self-hosted Model Context Protocol (MCP) server adhering to specification `2025-11-25`. The server exposes FormPilot's Active State Discovery (ASD) engine as 12 canonical tools for remote LLM clients, autonomous orchestrators, and conversational agents such as Alexa+.

---

## 2. Transport Architecture: Streamable HTTP

### 2.1 Endpoint
The MCP server is mounted at a unified endpoint:
```text
POST /mcp
GET  /mcp
```

### 2.2 Protocol Version Negotiation
* Supported Specification: `2025-11-25`.
* Initial Handshake Method: `initialize`.
* Response Headers:
  * `mcp-protocol-version: 2025-11-25`
  * `X-MCP-Protocol-Version: 2025-11-25`
  * `X-MCP-Server: FormPilot-MCP-Server`
* Negotiated Version: Mirrored in the JSON-RPC initialization result.

### 2.3 Message Exchange Mechanics
All client-to-server messages are transmitted as JSON-RPC 2.0 requests via HTTP POST.

1. Non-Streaming Response:
   * Client Header: `Accept: application/json` or default.
   * Response: Synchronous HTTP 200 OK with `Content-Type: application/json`.
2. Streaming Response:
   * Client Header: `Accept: text/event-stream`.
   * Response: Server-Sent Events stream with `Content-Type: text/event-stream` yielding JSON-RPC response frames (`event: message\ndata: {...}\n\n`).
3. Notifications:
   * Client notifications omitting an `id` field return HTTP 202 Accepted without a body, conforming directly to official MCP SDK expectations.

### 2.4 GET Endpoint Clarification
In Streamable HTTP (2025-11-25):
* `GET /mcp` with `Accept: text/event-stream` initiates an SSE stream for server-to-client notifications with keepalive pings.
* `GET /mcp` without `text/event-stream` returns informational status metadata:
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
* Protocol Rule: This informational JSON response is an operational health check convenience. It is not advertised as MCP protocol transport compliance.

---

## 3. The 12 Canonical Product Tools

| Tool Name | Operation Description | Required Arguments |
| :--- | :--- | :--- |
| `inspect_url` | Validates target URL safety, supported protocols, and automation feasibility. | `url` |
| `inspect_form` | Inspects visible DOM controls and identifies unsatisfied user goals. | `session_id` |
| `interpret_task` | Parses natural-language user instructions into structured goals and entity values. | `task_instruction` |
| `map_task_to_fields` | Maps structured task intent to candidate form fields with type validation. | `task_intent` |
| `generate_probe` | Generates semantic hypotheses and selects safe exploratory probe candidates. | `session_id` |
| `execute_safe_probe` | Dispatches exploratory probe with baseline DOM restoration and delta measurement. | `target`, `value`, `session_id` |
| `observe_state_delta` | Measures physical DOM mutations resulting from an action without restoring. | `target`, `value`, `session_id` |
| `confirm_effect` | Registers verified causal dependency edges in the Empirical Behavioral Graph. | `source`, `condition_value`, `effect`, `target`, `session_id` |
| `fill_field` | Fills a single visible control with native dispatch and live DOM verification. | `target`, `value`, `session_id` |
| `validate_form` | Verifies that all required fields are visible, filled, and satisfied. | `session_id` |
| `request_submission_confirmation` | Prepares pre-submission validation summary and confirmation metadata for user review. | `session_id` |
| `submit_form` | Dispatches final form submission and verifies affirmative confirmation banner. | `session_id` |

---

## 4. Session Context & State Isolation

1. Multi-Tenant Scoping:
   * Sessions are tracked via `session_id` (`MCP_<hex>`).
   * The client transport communicates the session identifier via the HTTP header `mcp-session-id` or in JSON-RPC parameters.
2. Context Isolation:
   * Each session maintains an independent Playwright browser context, page, `task_fingerprint`, and `form_fingerprint`.
   * Form hypotheses, empirical graph edges, and telemetry from Session A never leak into Session B.
3. Idempotency:
   * Read-only inspection and validation tools (`inspect_form`, `validate_form`) are strictly idempotent and do not mutate page state or empirical graphs.
   * Mutating tools (`fill_field`, `submit_form`) enforce DOM verification and prevent duplicate submission dispatches.

---

## 5. Transport Security & Error Sanitization

1. Cross-Origin Protection:
   * Incoming `Origin` headers are validated. Untrusted or malicious origins are blocked with HTTP 403 Forbidden.
2. Safe Failure Boundaries:
   * Malformed requests return standard JSON-RPC error codes (`-32700`, `-32600`, `-32601`, `-32602`, `-32603`).
   * Application-level errors return `isError: true` with structured diagnostic details.
   * Zero internal Python tracebacks, file paths, or credentials are leaked to clients.

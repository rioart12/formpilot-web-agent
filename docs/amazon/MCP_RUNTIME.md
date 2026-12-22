# FormPilot Model Context Protocol (MCP) Runtime Specification

**Protocol Specification:** MCP Spec 2025-11-25  
**Transport:** Streamable HTTP over HTTP POST / GET  
**Default Endpoint:** `http://127.0.0.1:8000/mcp`  
**Server Identifier:** `FormPilot-MCP-Server` (v1.0.0)

---

## 1. Architectural Overview

FormPilot exposes its Autonomous State-Discovery (ASD) form automation capabilities through a fully compliant Model Context Protocol (MCP) server.

The server operates over **Streamable HTTP transport**, allowing conversational systems (such as Alexa+, agent sidecars, and MCP clients) to programmatically inspect dynamic forms, parse natural-language instructions, probe causal dependencies, fill verified inputs, and manage form submissions without hardcoded selectors.

```mermaid
flowchart LR
    Client["Alexa+ / MCP Client"] -->|"POST /mcp (JSON-RPC 2.0)"| Streamable["Streamable HTTP Transport"]
    Streamable -->|"Protocol Handshake & Routing"| Dispatcher["JSON-RPC Dispatcher"]
    Dispatcher -->|"Session Scoping"| SessionMgr["Session Registry"]
    SessionMgr -->|"12 Canonical Tools"| ASD["FormPilot ASD Engine"]
    ASD -->|"Playwright Execution"| Browser["Live Browser DOM"]
    ASD -->|"Semantic Prior Reasoning"| Bedrock["Amazon Bedrock"]
```

---

## 2. Streamable HTTP Transport Specification

The transport complies with the unified endpoint model defined in the MCP 2025-11-25 specification:

* **Unified Endpoint:** All requests are directed to `/mcp`.
* **Request Method:** HTTP `POST` containing a JSON-RPC 2.0 object or array of objects.
* **Response Modes:**
  1. **Standard JSON:** When the client sends `Accept: application/json` (default), the server responds with `Content-Type: application/json`.
  2. **Streaming SSE:** When the client sends `Accept: text/event-stream`, the server streams the response via Server-Sent Events (`event: message\ndata: <json>\n\n`).
* **Protocol Headers:** Every response mirrors protocol metadata:
  * `X-MCP-Protocol-Version: 2025-11-25`
  * `X-MCP-Server: FormPilot-MCP-Server`
* **Health & Inspection (`GET /mcp`):** A `GET` request returns JSON server health metadata or initiates an SSE heartbeat stream.

---

## 3. Protocol Methods

### 3.1 `initialize`
Performs the initial protocol version and capability handshake.
```json
// Request
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "initialize",
  "params": {
    "protocolVersion": "2025-11-25",
    "capabilities": {"tools": {}},
    "clientInfo": {"name": "AlexaPlus-Client", "version": "1.0.0"}
  }
}

// Response
{
  "jsonrpc": "2.0",
  "id": 1,
  "result": {
    "protocolVersion": "2025-11-25",
    "capabilities": {
      "tools": {"listChanged": false}
    },
    "serverInfo": {
      "name": "FormPilot-MCP-Server",
      "version": "1.0.0"
    }
  }
}
```

### 3.2 `tools/list`
Returns the schemas of all 12 canonical product tools.
```json
// Request
{
  "jsonrpc": "2.0",
  "id": 2,
  "method": "tools/list",
  "params": {}
}
```

### 3.3 `tools/call`
Dispatches an invocation to an exposed tool with structured arguments.
```json
// Request
{
  "jsonrpc": "2.0",
  "id": 3,
  "method": "tools/call",
  "params": {
    "name": "inspect_url",
    "arguments": {"url": "http://127.0.0.1:8000/forms/d1_01_grant_scholarship.html"}
  }
}

// Response
{
  "jsonrpc": "2.0",
  "id": 3,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "{\"status\": \"ok\", \"is_safe\": true, \"support_level\": \"SUPPORTED\"}"
      }
    ],
    "isError": false
  }
}
```

---

## 4. The 12 Canonical Product Tools

| Tool Name | Key Parameters | Function | Output Highlights |
| :--- | :--- | :--- | :--- |
| `inspect_url` | `url` | Classifies URL safety and feasibility | `is_safe`, `support_level`, `normalized_url` |
| `inspect_form` | `session_id` | Discovers visible controls and missing goals | `total_visible_fields`, `missing_goals` |
| `interpret_task` | `task_instruction` | Natural language parsing via Bedrock | `objective`, `field_values`, `constraints` |
| `map_task_to_fields` | `task_intent`, `session_id` | Deterministic schema mapping and typing | `mapped_fields`, `hidden_required_fields` |
| `generate_probe` | `session_id` | Prior hypotheses and safe probe selection | `selected_probe`, `candidate_hypotheses` |
| `execute_safe_probe` | `target`, `value`, `session_id`| Atomic probe with DOM baseline restoration | `restoration_verified`, `confirmed_rules` |
| `observe_state_delta` | `target`, `value`, `session_id`| Non-restored DOM delta observation | `added_fields`, `removed_fields` |
| `confirm_effect` | `source`, `value`, `effect`, `target` | Registers rule in BehavioralGraph | `status: confirmed`, `rule` |
| `fill_field` | `target`, `value`, `session_id`| Native value dispatch with DOM check | `dom_verified: true`, `target`, `value` |
| `validate_form` | `session_id` | Checks all required goals satisfied | `is_valid: true`, `blocked_goals: []` |
| `request_submission_confirmation` | `session_id` | Pre-submission validation metadata | `is_ready_to_submit`, `requires_confirmation` |
| `submit_form` | `submit_target`, `session_id` | Dispatches submit and checks banner | `submission_dispatched`, `dom_verified` |

---

## 5. Multi-Session Isolation Model

To guarantee multi-client concurrency without cross-talk:
1. Every active browser workflow is anchored to a unique `session_id`.
2. Each session encapsulates an isolated Playwright `BrowserContext`, page instance, `BehavioralGraph`, and `GoalTracker`.
3. Calls to `tools/call` validate session ownership. Requests referencing non-existent or expired sessions return structured `SAFETY_BLOCKED` or `SESSION_ERROR` codes.
4. Consecutive sessions (e.g. Scholarship Application -> Corporate Wire Transfer) run in clean environments with zero shared state.

---

## 6. Security & Safety Model

* **Origin Validation:** Reject cross-site requests from prohibited or malicious origins (`403 Forbidden`).
* **URL Safety Gate:** Block local filesystem URIs (`file:///etc/passwd`), non-HTTP schemes (`gopher://`, `javascript:`), and blacklisted endpoints.
* **Restoration Invariant:** Exploratory probes are strictly atomic. After testing candidate values, the control is restored to baseline before proceeding.
* **Human Confirmation Gate:** Submission cannot proceed blindly without explicit user confirmation (`requires_human_confirmation: True`).
* **Zero Stack Trace Leaks:** Error conditions return clean JSON-RPC error objects with standardized codes (`-32602` Invalid Params, `-32000` Safety Blocked).

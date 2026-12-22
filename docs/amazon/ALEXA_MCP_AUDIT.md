# FormPilot MCP Architecture and Alexa+ Compliance Audit

**Document Version:** 1.0.0  
**Date:** September 21, 2026  
**Auditor:** FormPilot Core Engineering  
**Scope:** `mcp/server.py`, transport mechanisms, tool definitions, session boundaries, and Alexa+ compatibility.

---

## 1. Executive Summary

This forensic audit evaluates FormPilot's existing Model Context Protocol (MCP) implementation against the requirements of the **Alexa+ Track** and the **AWS Builder Mini Challenge**.

Prior to Phase 14A, FormPilot implemented a Python class named `FormPilotMCPServer` in `mcp/server.py` that exposed 10 tool methods wrapping the Autonomous State-Discovery (ASD) research engine. While the underlying methods executed real Playwright browser automation and Amazon Bedrock reasoning, **the implementation lacked a network transport layer, JSON-RPC 2.0 protocol framing, Streamable HTTP compliance, and multi-session isolation**.

This document details the audit findings across all 7 evaluation criteria and establishes the architectural requirements for Phase 14A remediation.

---

## 2. Detailed Audit Findings

### Criterion 1: MCP Specification and Version Compatibility
* **Current State:** Non-compliant.
* **Analysis:** The existing `mcp/server.py` implemented Python method signatures without protocol-level version negotiation. There was no JSON-RPC 2.0 handshake method (`initialize`), no version negotiation declaring support for specification `2025-11-25`, and no capability exchange (`capabilities.tools`).
* **Required Remediation:** Implement full JSON-RPC 2.0 protocol handling supporting specification `2025-11-25`, structured `initialize` request/response cycles, and client capability validation.

### Criterion 2: Transport Currently Implemented
* **Current State:** None (In-Process Python Method Calls Only).
* **Analysis:** The existing class was invoked solely via direct in-memory Python calls in unit tests (e.g. `await mcp.inspect_form()`). There was no standard I/O (`stdio`) or network transport running.
* **Required Remediation:** Implement network transport to enable external conversational agents (including Alexa+ runtimes, agent sidecars, and MCP clients) to communicate with FormPilot.

### Criterion 3: Whether Transport is Streamable HTTP
* **Current State:** No.
* **Analysis:** The codebase did not expose an HTTP POST endpoint capable of receiving JSON-RPC messages or streaming responses via Server-Sent Events (SSE).
* **Required Remediation:** Implement a Streamable HTTP transport compliant with MCP spec 2025-11-25 mounted at `/mcp` on the FastAPI server, supporting unified POST request dispatch, header mirroring, and both `application/json` and `text/event-stream` response modes.

### Criterion 4: Real FormPilot Functionality Invocation
* **Current State:** Verified Real Execution.
* **Analysis:** The tool implementations in `mcp/server.py` directly called genuine FormPilot backend modules:
  * `StateExtractor.extract_observation` (DOM extraction via Playwright)
  * `ActionExecutor.execute_and_restore` (physical browser probing and baseline restoration)
  * `RuleBasedEffectInferer.infer_effects` (causal rule classification)
  * `BedrockHypothesisProvider` (Amazon Bedrock LLM reasoning)
  * `BehavioralGraph` (empirical causal dependency tracking)
* **Finding:** The underlying logic is authentic; only the protocol and transport shells need to be built.

### Criterion 5: State-Awareness and Session Scoping
* **Current State:** Single-Session Global State (Vulnerable to Cross-Talk).
* **Analysis:** `FormPilotMCPServer` stored a single `self.page`, `self.browser_context`, and `self.graph`. If two concurrent requests arrived, they would collide on the same Playwright instance. Furthermore, tool signatures lacked `session_id`, `task_fingerprint`, and `form_fingerprint` parameters.
* **Required Remediation:** Transform `FormPilotMCPServer` into a session-aware multi-tenant registry where every state-mutating tool requires a verified `session_id`. Each session maps to an isolated browser context, behavioral graph, and event stream.

### Criterion 6: Tool Response Information Completeness
* **Current State:** Partially Adequate.
* **Analysis:** While methods like `execute_safe_probe` returned useful data (`added_fields`, `confirmed_rules`), other methods returned internal Python representations or dictionaries lacking standardized status envelopes (`status: "ok"`, human-readable summary, and structured metadata).
* **Required Remediation:** Standardize all tool return payloads into clean, structured JSON schemas conforming to MCP `CallToolResult` content blocks (`[{"type": "text", "text": "..."}]`).

### Criterion 7: Exposure of Internal Research and Debug State
* **Current State:** Moderate Exposure.
* **Analysis:** Methods such as `get_form_state` exposed raw DOM dump dictionaries with internal field metadata. Other methods exposed internal graph vertex sets and execution counters.
* **Required Remediation:** Expose only high-level product abstractions:
  * `inspect_form`: returns page title, field counts, visible IDs, and unfulfilled goals.
  * `execute_safe_probe`: returns probe parameters, restoration confirmation, and discovered causal delta.
  * `confirm_effect`: returns human-readable causal rule.
  Internal research graph mutation primitives and raw DOM attributes are encapsulated within the server.

---

## 3. Compliance Matrix (Pre-Phase 14A vs Target)

| Requirement | Pre-Phase 14A | Target Phase 14A | Status |
| :--- | :--- | :--- | :--- |
| MCP Spec Version | None | 2025-11-25 | UPGRADE REQUIRED |
| Transport Mechanism | In-memory Python | Streamable HTTP (POST /mcp) | UPGRADE REQUIRED |
| JSON-RPC 2.0 Framing | Missing | Strict RFC 7627 JSON-RPC 2.0 | UPGRADE REQUIRED |
| Multi-Session Scoping | Single-instance | Isolated `session_id` mapping | UPGRADE REQUIRED |
| Tool Discovery (`tools/list`) | Hardcoded docs | Dynamic JSON Schema discovery | UPGRADE REQUIRED |
| Real ASD Probing | Verified real | Verified real | MAINTAIN |
| Amazon Bedrock Integration | Verified real | Verified real (Active in path) | MAINTAIN |
| Error Handling | Raw exceptions | Structured MCP JSON-RPC errors | UPGRADE REQUIRED |
| Alexa+ Conversational Path | Conceptual | Real MCP + Simulated Adapter | UPGRADE REQUIRED |

---

## 4. Remediation Plan

1. **Implement `mcp/streamable_http.py`**:
   - Build a spec-compliant Streamable HTTP transport layer handling `POST /mcp` and `GET /mcp`.
   - Support JSON-RPC 2.0 methods: `initialize`, `notifications/initialized`, `ping`, `tools/list`, and `tools/call`.
   - Support both `application/json` and `text/event-stream` response modes.

2. **Refactor `mcp/server.py`**:
   - Introduce `MCPSessionContext` tracking isolated Playwright browser contexts, behavioral graphs, and goal trackers.
   - Enforce `session_id` validation across all 12 canonical tools.
   - Expose explicit JSON schemas for tool input parameters and return structured product-level outputs.

3. **Integrate with FastAPI (`backend/main.py`)**:
   - Mount the Streamable HTTP transport at `/mcp`.
   - Ensure MCP sessions share live state with the frontend WebSocket broadcaster.

4. **Implement Alexa+ Skill Adapter (`mcp/alexa_adapter.py`)**:
   - Create an adapter that maps conversational Alexa intents to MCP tool invocations.
   - Provide speech synthesis text and visual card metadata.

5. **Automate Verification**:
   - Build `tests/test_mcp_streamable_http.py` and `tests/test_alexa_adapter.py`.
   - Create `scripts/demo_alexa_mcp.py` to demonstrate end-to-end network tool execution.

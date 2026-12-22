# FormPilot: Hackathon Friction Log

**Document Version:** 1.0  
**Context:** Technical challenges and architectural friction documented during the implementation of FormPilot for the Amazon Developer Hackathon.  
**Format:** Problem -> Evidence -> Resolution -> Remaining Limitation.  
**Anti-Slop Rule:** Zero em dash characters across all text. Purely factual, reproducible technical records.

---

## 1. MCP Transport Ambiguity

- **Problem:** Ambiguity in Model Context Protocol (MCP) Streamable HTTP specification regarding HTTP request methods and notification handling.
- **Evidence:** When sending `notifications/initialized` without an `id` field, FastAPI originally returned `200 OK` with `{}`. Strict TypeScript clients (`@modelcontextprotocol/sdk` v1.30.0) threw a stream parser error because JSON-RPC notifications must not receive a response payload.
- **Resolution:** In `mcp/streamable_http.py`, inspected incoming requests: if the payload lacks an `id` field, the server explicitly returns `HTTP 202 Accepted` with an empty body.
- **Remaining Limitation:** The MCP specification does not strictly mandate whether servers must support SSE streaming on `GET /mcp` in addition to unary `POST /mcp`, requiring dual-mode implementation in the server.

---

## 2. Protocol Interoperability

- **Problem:** Protocol version negotiation discrepancy between client and server.
- **Evidence:** The client SDK sent `protocolVersion: "2025-11-25"`. If the server replied with an older draft string (e.g. `2024-11-05`), the SDK client rejected connection initialization during the handshake.
- **Resolution:** Configured `mcp/server.py` and `mcp/streamable_http.py` to negotiate and echo `2025-11-25` as the canonical protocol version.
- **Remaining Limitation:** Future revisions of the MCP specification may introduce breaking changes to tool schema definitions, requiring ongoing version branching.

---

## 3. Session Handling

- **Problem:** Preserving active browser instances and discovered behavioral graphs across discrete, stateless MCP tool invocations.
- **Evidence:** Calling `inspect_form` followed by `fill_field` as independent HTTP POST requests initially created separate Playwright browser contexts, resetting dynamic form state between tool calls.
- **Resolution:** Implemented multi-session tracking in `mcp/server.py` and `mcp/streamable_http.py` bound to the `mcp-session-id` HTTP request header, with a fallback to the active server session when running single-client flows.
- **Remaining Limitation:** If a client drops the `mcp-session-id` header during multi-client concurrent execution, the server cannot distinguish between session detachment and a new initialization request.

---

## 4. Tool Schema Issues

- **Problem:** Schema strictness and argument naming mismatches across tool callers.
- **Evidence:** Different test runners and callers passed parameter aliases: some called `fill_field` with `field_id`, while others used `target`. Some expected `revealed_fields` in probe outputs, while others looked for `discovered_dependencies`.
- **Resolution:** Added parameter normalization and return dictionary aliasing in `mcp/server.py`, ensuring both canonical schema keys (`target`, `op`, `value`) and caller aliases (`field_id`, `field`) resolve seamlessly.
- **Remaining Limitation:** Maintaining backward compatibility aliases slightly enlarges the tool wrapper footprint.

---

## 5. Browser State Synchronization

- **Problem:** Race condition between physical DOM mutations (CSS transitions, DOM re-renders) and agent observation.
- **Evidence:** When probing `#academic_track = "institutional"`, the client-side JavaScript took ~50 ms to unhide `#grant_code_container`. If the state delta engine extracted the DOM too early, the revealed container registered as still hidden (`offsetParent === null`).
- **Resolution:** Implemented the Section 18 Stabilization Protocol in `asd_agent/observation/stabilization.py`: polling DOM mutation observers with a debounced threshold before calculating structural deltas.
- **Remaining Limitation:** Heavy client-side frameworks with complex animation libraries may require slightly larger stabilization timeouts (up to 300 ms).

---

## 6. Benchmark versus Product Separation

- **Problem:** Risk of benchmark test harnesses polluting the production user experience.
- **Evidence:** Early iterations of the web client exposed raw research toggles (F1-F6 categories, epsilon-greedy exploration sliders, telemetry counters) that confused non-technical product reviewers.
- **Resolution:** Split the application cleanly into Product Mode (`/`) and Developer / Research Mode (`/research`). Product Mode provides only URL entry, natural-language prompt, live viewport, and learned dependency cards.
- **Remaining Limitation:** Advanced research telemetry must be accessed via the dedicated `/research` route.

---

## 7. Remote Deployment Limitations

- **Problem:** Headless browser automation requires containerized environments with pre-installed Chromium binaries and Xvfb / display drivers.
- **Evidence:** Running standard lightweight Alpine Linux containers fails on Playwright launch due to missing shared system libraries (`libnss3`, `libasound2`, `libatk-bridge`).
- **Resolution:** Documented an AWS ECS / Fargate deployment architecture using `mcr.microsoft.com/playwright/python:v1.49.0-noble` with pre-compiled browser dependencies in `docs/amazon/REMOTE_DEPLOYMENT.md`.
- **Remaining Limitation:** Serverless environments like AWS Lambda have execution timeout limits (15 minutes) and strict container size limits that constrain full-browser multi-step workflows.

---

## 8. Alexa+ Environment Access Limitation

- **Problem:** Inability to perform native end-to-end testing against live Amazon Alexa+ Developer Console infrastructure.
- **Evidence:** The team lacked active Amazon Alexa+ Developer sandbox credentials and enterprise AWS skill provisioning during the hackathon cycle.
- **Resolution:** Formally classified FormPilot under **Status B: VERIFIED MCP, ALEXA+ ENVIRONMENT UNAVAILABLE**. Implemented a simulated Alexa+ intent adapter (`mcp/alexa_adapter.py`) and a standalone verification script (`scripts/demo_alexa_mcp.py`) exercising the exact conversational tool path.
- **Remaining Limitation:** Native certification on the Amazon Alexa Developer Portal remains to be performed when production credentials become available.

---

## 9. Testing and Observability Issues

- **Problem:** Long test execution times due to real headless browser lifecycles across 166 test cases.
- **Evidence:** Running the full pytest suite took approximately 180 seconds because tests launch real Playwright Chromium contexts, stabilize DOM trees, and measure physical mutations.
- **Resolution:** Separated fast unit tests (`pytest tests/ -k "not e2e"`) from comprehensive E2E validation (`pytest tests/e2e/`), and added automated progress logging during full runs.
- **Remaining Limitation:** Full regression testing requires ~3 minutes, which is necessary for physical DOM fidelity but requires patience during CI/CD checks.

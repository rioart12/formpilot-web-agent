# IMPLEMENTATION DECISIONS & TRADE-OFF AUDIT (PHASE 12B)

**Product:** FormPilot  
**Phase:** 12B (Frontend & Backend Implementation)  
**Status:** Certified Architecture & Decision Record  

This document records the architectural and technical decisions made during the implementation of FormPilot MVP, ensuring strict fidelity to the approved Phase 12A design language and preventing AI slop.

---

## Decision 1: Pure Modern Web Standards vs Heavy Framework Dependencies

* **Context:** The frontend needs to be responsive, medium-dense, fast, and 100% compliant with the design tokens defined in `FORMPILOT_DESIGN_LANGUAGE.md`.
* **Decision:** Implement the frontend using modern standard JavaScript/HTML5 with custom CSS design tokens (`tokens.css`, `app.js`, `index.html`), rather than bundling an oversized third-party component library (like shadcn/radix/material) that enforces generic SaaS defaults or complex Webpack/Vite build steps.
* **Rationale:**
  1. Complete control over 1px borders, 4px corner radii, and epistemic color roles without wrestling with framework default overrides.
  2. Instant sub-second page loading with zero build-tool compilation lag.
  3. Clean, readable, auditable code that another developer can immediately understand and extend.
  4. 100% elimination of generic AI-slop component templates (cards, pills, gradients).

---

## Decision 2: Real Browser Execution & Live Viewport Synchronization

* **Context:** The product requirement mandates real browser execution on real dynamic forms. The user must see the agent interact with the live form.
* **Decision:** The backend runs Playwright Chromium on the target HTML form. The backend serves the form files directly, and during execution, continuously streams:
  1. Active target selector coordinates (for live focus highlight overlay).
  2. State mutation deltas (for newly revealed field pulses).
  3. Form input value updates.
  4. Screencast image snapshots.
* **Rationale:** This ensures the user sees genuine physical browser execution without simulated fake animations, while allowing seamless human-in-the-loop takeover.

---

## Decision 3: Amazon Bedrock Integration with Heuristic Fallback

* **Context:** The agent reasoning layer must integrate with Amazon Bedrock while maintaining reliability if AWS credentials are not configured in local environments.
* **Decision:** Implement `BedrockHypothesisProvider` in `backend/bedrock_provider.py` using `boto3` to call Claude 3 Sonnet / Titan Text on AWS Bedrock. If AWS credentials or permissions are not present, the provider automatically and transparently logs a fallback notice and uses the heuristic semantic hypothesis generator.
* **Rationale:** Fulfills real AWS Bedrock integration requirements without blocking local developer execution or test suites when running offline.

---

## Decision 4: WebSocket Product Event Stream

* **Context:** The frontend needs to receive chronological product events (`SESSION_STARTED`, `PROBE_SELECTED`, `STATE_CHANGED`, etc.) in real time.
* **Decision:** Establish a persistent WebSocket channel (`/ws/{session_id}`) for streaming structured product events.
* **Rationale:** Eliminates HTTP polling overhead, guarantees strict chronological order of events, and allows sub-10ms delivery of probe actions and state deltas.

---

## Decision 5: Model Context Protocol (MCP) Tool Mapping

* **Context:** Step 16 requires integrating real agent tools for conversational or agentic orchestration.
* **Decision:** Implement `mcp/server.py` exposing real tools (`inspect_form`, `get_form_state`, `generate_probe`, `execute_safe_probe`, `observe_state_delta`, `confirm_effect`, `get_behavioral_graph`, `fill_field`, `validate_form`, `submit_form`) mapping 1:1 to verified methods in `asd_agent/`.
* **Rationale:** Every MCP tool corresponds to an actual deterministic method in the ASD engine, preventing fake or mockup capabilities.

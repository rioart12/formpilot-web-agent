# FormPilot: Product Feedback for the Amazon Developer Hackathon

**Document Version:** 1.0  
**Context:** Hackathon Track Submissions (Alexa+ Track & AWS Builder Mini Challenge)  
**Tone:** Engineering-grounded, candid, evidence-based. Zero marketing fluff. Zero em dash characters.  

---

## 1. What problem is most painful?

**The Pain:**  
Traditional LLM agents and web scrapers assume the Document Object Model (DOM) is static. In reality, web forms are stateful dynamic programs. Required inputs are frequently hidden behind conditional selectors, multi-hop cascades, or debounced server-side validations.

**Evidence from Implementation:**  
During our 150-trial empirical benchmark on DynamicFormBench, zero-shot ReAct agents failed in **88% of dynamic scenarios**. They either attempted to fill selectors that did not exist yet, hallucinated values into wrong fields, or submitted prematurely and were rejected by client-side validation.

---

## 2. What part of FormPilot is most useful?

**The Core Value:**  
The **Active State-Effect Discovery (ASD) probe loop with baseline state restoration**.

Instead of guessing or blindly submitting, FormPilot:
1. Detects when a user goal cannot be satisfied by currently visible inputs.
2. Formulates a safe hypothesis using Amazon Bedrock semantic priors.
3. Tests a candidate select/radio option in the real browser.
4. Measures the exact DOM mutation delta (+1 revealed input container).
5. Restores the baseline form state before continuing.
6. Commits the discovered rule into an empirical behavioral graph.

This ensures that the agent only attempts actions grounded in verified physical browser evidence.

---

## 3. What was confusing?

**Implementation Confusion:**  
1. **Model Context Protocol (MCP) Streamable HTTP Transport Nuance:**  
   The boundary between unary HTTP `POST /mcp` (for JSON-RPC 2.0 messages) and streaming `GET /mcp` (for Server-Sent Events) is often blurred in community documentation. Testing with the official `@modelcontextprotocol/sdk` revealed that client runtimes strictly expect `HTTP 202 Accepted` for JSON-RPC notifications (e.g. `notifications/initialized`), rather than standard `200 OK` with null bodies.
2. **Session Persistence across MCP Tool Calls:**  
   Because MCP tools are stateless function calls by default, maintaining live Playwright browser context across 12 discrete sequential tool invocations required careful session binding via the `mcp-session-id` HTTP header.

---

## 4. What should be improved next?

1. **Multi-Variable Conjunctive Dependency Discovery:**  
   FormPilot currently optimizes for single-variable exploratory probing (e.g. selecting Option A reveals Field B). When a form requires two simultaneous conditions (e.g. Country = 'US' AND Entity = 'Corporate' before Field C appears), single-variable probing detects a capability boundary and halts. Expanding the probe selector to handle combinatorial search within a strict safety budget is the next logical step.
2. **Streaming Audio Voice Feedback for Alexa+:**  
   Because physical browser automation requires DOM stabilization (~440 ms per step), Alexa voice users benefit from intermediate audio cues (e.g. "Inspecting form...", "Found grant code requirement...") to bridge conversational turn timeouts.

---

## 5. What makes the product technically distinctive?

FormPilot differs fundamentally from typical "LLM wrapper" browser extensions:
- **Zero Blind Guessing:** Never submits without verified live DOM confirmation of every input value.
- **Empirical Grounding:** Accepts dependencies only after physical DOM delta observation (+1 container revealed, required attribute toggled), not based on LLM predictions alone.
- **Non-Destructive Exploration:** Probes are constrained to reversible controls with mandatory baseline restoration.
- **Governance Gate:** Submissions are gated behind explicit human review cards showing exact proposed values and discovered dependencies.
- **Clean Protocol Separation:** The agent core is agnostic to transport, exposed cleanly via 12 canonical MCP tools over Streamable HTTP.

---

## 6. What part of the Amazon integration was useful?

1. **Amazon Bedrock Converse API (`boto3`):**  
   Using Claude 3.5 Sonnet on Bedrock via `bedrock-runtime.converse()` provided high reliability in parsing unstructured natural language instructions into structured parameter dictionaries without prompt drift.
2. **Model Context Protocol as an Open Standard:**  
   Amazon's adoption of the MCP standard allows a single self-hosted server to bridge conversational voice agents, desktop tools, and remote cloud runtimes through a unified protocol.

---

## 7. What could make the Amazon integration stronger?

1. **Official Standalone Alexa+ MCP Simulator CLI:**  
   Providing a lightweight local CLI tool (e.g. `@amazon/alexa-mcp-cli`) that parses an MCP server's `tools/list` output and simulates voice utterances directly against `localhost:8000/mcp` would drastically streamline developer testing before deploying to cloud developer consoles.
2. **Native JSON Schema Enforcement in Bedrock Converse:**  
   Extending Bedrock's Converse API with direct JSON Schema output constraints (similar to JSON mode) would eliminate the need for secondary regex parsing or fallback error handling in high-throughput automation pipelines.

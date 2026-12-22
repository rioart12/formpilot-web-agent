# FormPilot

FormPilot is an autonomous web agent that completes complex dynamic forms by discovering hidden field dependencies during live browser execution.

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)
[![Playwright](https://img.shields.io/badge/Playwright-Automated-green.svg)](https://playwright.dev/)
[![MCP Spec 2025-11-25](https://img.shields.io/badge/MCP-2025--11--25%20Streamable%20HTTP-orange.svg)](https://modelcontextprotocol.io/)
[![AWS Bedrock](https://img.shields.io/badge/AWS-Amazon%20Bedrock%20Integrated-yellow.svg)](https://aws.amazon.com/bedrock/)
[![Tests Passing](https://img.shields.io/badge/Tests-166%20Passing%20(100%25)-brightgreen.svg)](./tests/)
[![DynamicFormBench](https://img.shields.io/badge/Benchmark-150%20Trials%20Validated-purple.svg)](./experiments/)

---

## The Problem

Dynamic web forms are rarely static field-and-value mappings. In real-world enterprise, government, and financial workflows:
- Selecting an option reveals previously hidden mandatory inputs.
- Modifying a parent dropdown changes the allowed options or validation constraints of downstream controls.
- Asynchronous debounced checks validate values on blur before enabling next steps.

Standard LLM web agents snapshot the Document Object Model (DOM) once, predict field values, and attempt a single-pass submission. When a required field is not yet visible in the DOM, static agents fail silently, hallucinate targets, or get blocked by validation errors. In our 150-trial benchmark on dynamic forms, static agents achieved only a 12% completion rate.

---

## What FormPilot Does

FormPilot combines direct autofill with an active exploratory feedback loop:

1. **Inspect:** Reads visible controls, types, and current validation states from the target webpage.
2. **Interpret:** Parses the user natural language instruction into structured values using Amazon Bedrock.
3. **Map:** Determines which target values match currently visible fields.
4. **Decide:** If all required goals match visible fields, FormPilot fills them directly.
5. **Discover (Only When Blocked):** If a required goal has no visible field, FormPilot formulates a safe hypothesis, selects an exploratory probe, and measures the resulting DOM mutation.
6. **Replan & Verify:** Registers the discovered causal dependency, replans the field sequence, fills every input, and verifies each value directly in the live browser DOM.
7. **Confirm & Submit:** Halts before final submission, presents a human-verifiable evidence card, and submits upon confirmation.

---

## Why It Is Different

FormPilot does not rely on brute-force re-prompting or blind guessing. Its key architectural differentiators are:

- **Direct Autofill When Possible:** Standard static forms are filled immediately without unnecessary exploratory overhead.
- **Active Discovery Only When Necessary:** Exploratory probing activates only when an unsatisfied goal indicates a missing target input.
- **Atomic Safe Probing:** Probes are constrained to non-destructive controls (dropdown selects, radios) with verified baseline restoration to prevent leaving dirty inputs.
- **Physical Browser State Evidence:** Latent dependencies are accepted only when observed through actual DOM mutations (+1 revealed container, altered requirement attribute), never on LLM speculation alone.
- **Verified State Effects:** Discovered relationships are stored in an empirical behavioral graph, ensuring the agent learns form structure permanently for that session.
- **Replanning from Observed State:** The agent updates its execution plan dynamically based on physical page changes rather than static assumptions.

---

## How It Works

```text
User Task + URL
      |
      v
+-------------------------------+
|       FormPilot UI / MCP      |
+---------------+---------------+
                |
                v
+-------------------------------+
|     Task Interpreter (Bedrock)|
+---------------+---------------+
                |
                v
+-------------------------------+
|          Field Mapper         |
+---------------+---------------+
                |
                v
        [All Fields Visible?]
         /                 \
     (Yes)                 (No)
       /                     \
      v                       v
[Direct Autofill]     [Active State Discovery]
      |               - Safe Probe Selection
      |               - Baseline State Snapshot
      |               - Execute Probe in Playwright
      |               - Measure DOM Mutation Delta
      |               - Restore Baseline State
      |               - Confirm Verified Causal Edge
      |                       |
      +-----------<-----------+
      |
      v
+-------------------------------+
|     Native Field Dispatch     |
|   (Live DOM Post-Fill Verify) |
+---------------+---------------+
                |
                v
+-------------------------------+
|   Goal Satisfaction Validator |
+---------------+---------------+
                |
                v
+-------------------------------+
| Pre-Submission Review Gate    |
+---------------+---------------+
                |
                v
+-------------------------------+
| Submission & Banner Check     |
+-------------------------------+
```

---

## Example: D1 Grant Scholarship Discovery

1. **Target URL:** `http://127.0.0.1:8000/forms/d1_01_grant_scholarship.html`
2. **User Goal:** `"Complete this scholarship application for Dr. Robert Chen from Stanford using lab grant code LAB-992."`
3. **Initial Observation:** Form displays 3 controls: `applicant_name`, `institution`, and `academic_track`. The input `#grant_code` is hidden (`display: none`).
4. **Unsatisfied Goal:** The agent extracts `grant_code = "LAB-992"` but finds no visible target in the DOM.
5. **Safe Probe:** FormPilot selects `academic_track = "Postdoctoral Research"` as a candidate probe.
6. **DOM Delta:** The browser fires its change listener, unhiding `#grant_code_container`. The delta engine measures: `+1 field revealed (grant_code)`.
7. **Verified Edge:** FormPilot records: `academic_track == 'Postdoctoral Research' -> REVEALS -> grant_code`.
8. **Autofill:** The agent selects Postdoctoral Research, reveals the input, and populates all 4 fields.
9. **DOM Verification:** Live DOM check confirms `#applicant_name` has `"Dr. Robert Chen"` and `#grant_code` has `"LAB-992"`.
10. **Confirmation:** The UI presents the review card: `"All required fields completed. 1 workflow dependency verified."` User confirms, and submission succeeds.

---

## Amazon Integration

FormPilot provides verified self-hosted infrastructure and conversational adapters for the Amazon Developer Hackathon:

### 1. Verified Self-Hosted MCP Streamable HTTP Integration
- Implements Model Context Protocol specification `2025-11-25` mounted at `/mcp`.
- Handles JSON-RPC 2.0 messages over HTTP `POST` (returning `200 OK` for requests and `202 Accepted` for notifications).
- Supports streaming via `GET /mcp` (`Accept: text/event-stream`) and JSON health metadata.
- Tested and verified with the official `@modelcontextprotocol/sdk` (TypeScript SDK v1.30.0) across all 8 protocol stages.

### 2. Amazon Bedrock Runtime
- Leverages `anthropic.claude-3-5-sonnet-20241022-v2:0` via the AWS Bedrock Converse API for unstructured goal interpretation and semantic prior hypotheses.
- Includes a verified local semantic prior fallback ensuring offline determinism when cloud credentials are not present.

### 3. Simulated Alexa+ Experience
- Provides conversational intent adapters (`CompleteFormIntent`, `InspectFormIntent`, `ConfirmSubmitIntent`) mapping voice-style utterances to MCP tool invocations.
- Runnable via the Product UI conversational toggle and standalone CLI demo (`python scripts/demo_alexa_mcp.py`).

### 4. Native Alexa+ Developer Console Status
- **Status Declaration:** **Status B: VERIFIED MCP, ALEXA+ ENVIRONMENT UNAVAILABLE**.
- Due to the unavailability of an active Amazon Alexa+ Developer Console enterprise environment, native cloud skill deployment was not executed. Protocol compliance is guaranteed at the self-hosted MCP transport boundary.

---

## MCP Tools

FormPilot exposes 12 canonical tools under MCP specification `2025-11-25`:

| Tool | Purpose |
|:---|:---|
| `inspect_url` | Checks URL safety, protocol support, and automation feasibility. |
| `inspect_form` | Extracts visible inputs, selects, radios, and validation states. |
| `interpret_task` | Parses natural language instructions into structured parameters via Bedrock. |
| `map_task_to_fields` | Maps task parameters to observed form controls with type checks. |
| `generate_probe` | Generates candidate exploratory probes for unsatisfied goals. |
| `execute_safe_probe` | Executes an atomic probe with verified baseline state restoration. |
| `observe_state_delta` | Quantifies physical DOM mutations caused by an interaction. |
| `confirm_effect` | Registers verified causal rules in the empirical behavioral graph. |
| `fill_field` | Populates a single control with native dispatch and live DOM confirmation. |
| `validate_form` | Validates form constraints and checks required goal satisfaction. |
| `request_submission_confirmation` | Prepares review card metadata before committing submission. |
| `submit_form` | Clicks submit and verifies affirmative confirmation banner in live DOM. |

---

## Safety & Governance

FormPilot enforces strict safeguards at every stage of execution:

- **URL Safety Validation:** Rejects `file://`, `javascript:`, non-standard ports, private IP ranges, and unsupported page categories (CAPTCHAs, raw payment gateways).
- **Safe Probe Constraints:** Never probes submit buttons, delete actions, or sensitive financial triggers. Probes are restricted to reversible selects and radios.
- **Baseline Restoration Verification:** Restores initial form state after every exploratory probe and verifies that inputs are clean before proceeding.
- **Confirmation Before Submission:** Halts before final form submission, presenting an explicit review card for human sign-off.
- **Session Isolation:** Isolates Playwright browser contexts per session ID, guaranteeing zero cross-scenario data leakage.
- **Sanitized Error Output:** Returns standardized JSON-RPC error codes without leaking internal stack traces or environment variables.

---

## Verification & Test Metrics

FormPilot is backed by extensive automated verification:

- **17 Dedicated MCP Tests:** Comprehensive protocol conformance, transport edge cases, session isolation, and 12-tool workflow validation.
- **166 Full Repository Tests:** 100% pass rate across unit, integration, benchmark invariants, and E2E browser flows (`pytest tests/ -v`).
- **Official MCP Inspector Client:** 8/8 stages verified using `@modelcontextprotocol/sdk` (v1.30.0) with traces saved to `experiments/amazon/mcp_inspector/`.
- **DynamicFormBench:** 150 empirical trials across 6 dynamic form categories (100% ASD completion rate vs 12% baseline).
- **Transport Latency:** Pure MCP transport round-trip p50 = `25.96 ms` (Target: `< 500 ms`). Physical browser step p50 = `442.97 ms`.

---

## Supported & Unsupported Page Boundaries

| Category | Status | Details |
|:---|:---:|:---|
| **Single-Page Dynamic Forms** | Fully Supported | Conditional reveals, option mutations, debounced validations. |
| **Multi-Step Wizard Forms** | Fully Supported | Step-by-step state discovery, breadcrumb navigation. |
| **Static Web Forms** | Fully Supported | Direct one-pass autofill without discovery overhead. |
| **Multi-Condition Conjunctive Forms** | Partial Support | Single-variable probing detects boundaries; pauses for human takeover. |
| **CAPTCHA / Cloudflare Challenges** | Not Supported | Immediately flagged by safety validator; halts safely without guessing. |
| **Direct Credit Card iFrames** | Not Supported | Blocked by safety filter; requires direct human entry. |

---

## Run Locally

### 1. Prerequisites
- Python 3.10+
- Node.js 18+ (for official MCP inspector client)
- Google Chrome or Chromium (installed via Playwright)

### 2. Setup
```bash
git clone https://github.com/your-username/formpilot.git
cd formpilot

python -m venv venv
# Windows:
.\venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

pip install -e .
playwright install chromium
npm install @modelcontextprotocol/sdk
```

### 3. Launch Server
```bash
uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/) in your browser.

---

## Reproducing the Canonical Scenario

1. Navigate to [http://127.0.0.1:8000/](http://127.0.0.1:8000/).
2. Target URL defaults to: `/forms/d1_01_grant_scholarship.html`.
3. Natural Language Task defaults to:  
   `"Complete this scholarship application for Dr. Robert Chen from Stanford using lab grant code LAB-992."`
4. Click **Start FormPilot**.
5. Watch the agent inspect the form, activate safe probing on Academic Track, discover the revealed Grant Code field, populate all values, and pause at the pre-submission confirmation gate.
6. Click **Confirm & Submit** to finalize the application.

To run the same workflow via the official MCP TypeScript client:
```bash
node scripts/run_mcp_inspector_client.js
```

To run the simulated Alexa+ conversational flow:
```bash
python scripts/demo_alexa_mcp.py
```

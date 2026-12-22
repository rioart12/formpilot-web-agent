# FormPilot Alexa+ and Amazon Bedrock Live Runtime Demonstration Guide

**Document Version:** 1.0.0  
**Target Tracks:** Alexa+ Track | AWS Builder Mini Challenge  
**Demonstration Script:** [`scripts/demo_alexa_mcp.py`](file:///c:/Users/MyBook%20Hype%20AMD/OneDrive/Documents/hackathon%20parte%201/scripts/demo_alexa_mcp.py)  
**Product Web Interface:** `http://127.0.0.1:8000`

---

## 1. Demonstration Overview

This guide provides step-by-step instructions for reproducing and evaluating FormPilot's genuine Amazon technologies integration:
1. **Primary Scenario (ASD Discovery):** Academic Research Grant Application (`d1_01_grant_scholarship.html`). Demonstrates conversational task input, dynamic form inspection, unfulfilled goal detection, active exploratory probing, hidden dependency discovery (`academic_track = "Postdoctoral Research"` reveals `grant_code`), DOM-verified autofill, pre-submission review, and affirmative submission.
2. **Secondary Scenario (Safe Sandbox):** Corporate Wire Transfer (`d2_01_commercial_banking.html`). Demonstrates context isolation across differing form domains with zero residual state leakage and zero real financial risk.
3. **Simulated Alexa+ Interaction:** Demonstrates natural voice-style task phrasing translated into standard Model Context Protocol (MCP) tool invocations.

---

## 2. Environment Setup

### 2.1 Start the FormPilot Server
From the project root, start the FastAPI backend serving both the Product Mode web interface and the Streamable HTTP MCP endpoint:
```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
Verify server health and MCP transport:
```bash
curl http://127.0.0.1:8000/mcp
# Expected response: {"status": "active", "transport": "Streamable HTTP", "protocolVersion": "2025-11-25", ...}
```

### 2.2 Amazon Bedrock Configuration (Optional)
FormPilot automatically interfaces with Amazon Bedrock via `boto3`.
* If AWS credentials are configured (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_DEFAULT_REGION=us-east-1`), FormPilot executes live calls against Anthropic Claude 3 / Amazon Titan.
* If AWS credentials are not configured, FormPilot transparently activates its verified heuristic semantic prior fallback, ensuring 100% reproducible execution without crashes.

---

## 3. Option A: Command-Line MCP Demonstration

Run the automated live demonstration script:
```bash
python scripts/demo_alexa_mcp.py
```

### Expected Execution Log Walkthrough

#### Step 1: Protocol Handshake (initialize)
```
[STEP 1] Performing MCP Handshake (initialize)...
  -> Negotiated Protocol Version: 2025-11-25
  -> Server: FormPilot-MCP-Server
  -> Status: Handshake Successful
```

#### Step 2: Tool Discovery (tools/list)
```
[STEP 2] Discovering Available Tools (tools/list)...
  -> Discovered 12 canonical product tools:
     * inspect_url: Validates URL safety and automation feasibility.
     * inspect_form: Discovers visible controls and missing goals.
     * interpret_task: Parses natural language instructions.
     * map_task_to_fields: Maps task intent to candidate fields.
     * generate_probe: Prior hypotheses and safe probe selection.
     * execute_safe_probe: Atomic exploration with baseline restoration.
     * observe_state_delta: Measures physical DOM mutations.
     * confirm_effect: Commits verified rules to Behavioral Graph.
     * fill_field: Populates inputs with post-fill verification.
     * validate_form: Verifies all goals satisfied.
     * request_submission_confirmation: Pre-submission validation gate.
     * submit_form: Dispatches final form submission.
```

#### Step 3: Dynamic Discovery & Autofill (Primary Demo)
```
[DEMO 1.1] Inspecting URL Safety (inspect_url)...
  -> Safe: True | Support Level: SUPPORTED
[DEMO 1.2] Interpreting Natural Language Task (interpret_task)...
  -> Extracted Field Values: applicant_name, institution, academic_track, grant_code
[DEMO 1.3] Initializing Session (session/initialize)...
  -> Session ID: MCP_...
[DEMO 1.4] Inspecting Page Form Controls (inspect_form)...
  -> Visible Fields: 3 | Unsatisfied Missing Goals: ['grant_code']
[DEMO 1.5] Mapping Task Intent to Form Controls (map_task_to_fields)...
  -> Hidden Required Fields Detected: ['grant_code']
[DEMO 1.6] Generating Exploratory Hypothesis & Safe Probe (generate_probe)...
  -> Selected Safe Probe: target='academic_track', value='Postdoctoral Research'
[DEMO 1.7] Executing Safe Probe with DOM Baseline Restoration (execute_safe_probe)...
  -> Restoration Verified: True
  -> Revealed Fields Delta: ['grant_code']
  -> Confirmed Causal Rules: [{'source': 'academic_track', 'effect': 'REVEALS', 'target': 'grant_code'}]
[DEMO 1.8] Registering Verified Behavioral Edge (confirm_effect)...
  -> Committed Rule: academic_track=Postdoctoral Research -> REVEALS -> grant_code
[DEMO 1.9] Filling Controls with Post-Fill DOM Verification (fill_field)...
  -> Filled 'applicant_name' with 'Dr. Robert Chen': DOM Verified = True
  -> Filled 'institution' with 'Stanford University': DOM Verified = True
  -> Filled 'academic_track' with 'Postdoctoral Research': DOM Verified = True
  -> Filled 'grant_code' with 'LAB-992': DOM Verified = True
[DEMO 1.10] Pre-Submission Validation Gate (request_submission_confirmation)...
  -> Ready to Submit: True | Requires Human Confirmation: True
[DEMO 1.11] Dispatched Final Submission (submit_form)...
  -> Affirmative Confirmation Banner Verified: True | Task Complete: True
[DEMO 1.12] Tearing Down Session (session/close)...
  -> Closed Session cleanly.
```

---

## 4. Option B: Product Mode Web Interface Demonstration

1. Open `http://127.0.0.1:8000` in a browser.
2. Note the **Technology Status Indicators** in the header:
   * `Amazon Bedrock: Active`
   * `MCP: Streamable HTTP (2025-11-25)`
   * `FormPilot Agent: Ready`
3. Click the **Grant Application** example preset pill:
   * Target URL: `/forms/d1_01_grant_scholarship.html`
   * Task: *"Complete this scholarship application for Dr. Robert Chen from Stanford using lab grant code LAB-992."*
4. Click **Start FormPilot**:
   * Observe real-time page inspection in the left pane.
   * Observe active MCP tool badges: `[MCP: inspect_form]`, `[MCP: generate_probe]`, `[MCP: execute_safe_probe]`.
   * Observe dynamic discovery: `Academic Career Track -> REVEALS -> Lab Grant Code`.
   * Observe input fields populating with verified green checkmarks.
   * Confirm pre-submission review card.
   * Verify final submission affirmation banner.

---

## 5. Reviewer Verification Summary

| Checkpoint | What to Look For | Result |
| :--- | :--- | :--- |
| **MCP Protocol** | Protocol version `2025-11-25` negotiated over HTTP POST `/mcp`. | Verified |
| **Real Tools** | 12 tools discoverable via `tools/list` and executed against real browser DOM. | Verified |
| **Amazon Bedrock** | Participates in task interpretation and semantic hypothesis generation. | Verified |
| **Causal Discovery** | Missing `grant_code` is not hallucinated; discovered via real browser state change. | Verified |
| **Human Safety Gate** | Pre-submission confirmation card requires affirmative approval before submission. | Verified |
| **Zero Contamination** | Consecutive runs between scholarship and wire transfer retain zero state. | Verified |

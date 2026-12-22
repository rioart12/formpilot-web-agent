# FormPilot: Hackathon Demo Video Script

**Target Duration:** 2 minutes 50 seconds (under 3-minute hackathon limit)  
**Target Tracks:** Alexa+ Track & AWS Builder Mini Challenge  
**Tone:** Engineering-focused, utilitarian, evidence-driven, zero marketing fluff.  

---

## Video Timeline Overview

| Timestamp | Section | Visual Focus | Core Message |
|:---|:---|:---|:---|
| **0:00 - 0:28** | The Problem | Split screen: Static LLM failing on dynamic form | Why standard LLM autofill fails on real dynamic web forms |
| **0:28 - 0:58** | The Solution (ASD) | Architectural diagram + Scientific Observe-Probe-Infer loop | Active State-Effect Discovery and empirical causal modeling |
| **0:58 - 1:58** | Live Product Demo | FormPilot UI + Headed Playwright Browser in real time | Natural prompt autofill on D1 Scholarship form with hidden grant code |
| **1:58 - 2:38** | Amazon Bedrock & MCP Runtime | Streamable HTTP terminal trace + MCP Inspector client | MCP Spec 2025-11-25 conformance, 12 canonical tools, Bedrock runtime |
| **2:38 - 2:50** | Evaluation & Summary | DynamicFormBench 150-trial data table + test suite metrics | 100% task completion vs 12% baseline, 166 passing tests |

---

## Second-by-Second Script & Production Cues

### Part 1: The Problem (0:00 - 0:28)

**Visual Cues (0:00 - 0:12):**
- Screen recording opens showing a modern dynamic web form (D1 Grant Scholarship Application).
- Standard single-pass autofill script or LLM prompt attempts to submit the form based purely on initial DOM inspection.
- The submission is rejected because selecting "Institutional Scholarship" reveals a mandatory hidden field: "Lab Grant Code (Format: LAB-XXX)". The static agent fails because it could not see the field initially.

**Voiceover (0:00 - 0:14):**
> "Most AI web agents operate in a naive observation-action loop: they snapshot the Document Object Model once, predict field values, and press submit. In modern dynamic web applications, this approach consistently fails."

**Visual Cues (0:12 - 0:28):**
- Screen highlights three real-world dynamic behaviors:
  1. Conditional DOM reveals (hidden inputs appearing on select changes)
  2. Debounced asynchronous server-side validations
  3. Dynamic inter-field cascades where modifying field A invalidates field B.
- An alert box appears: "Submission Blocked: Missing required field `grant_code`".

**Voiceover (0:14 - 0:28):**
> "Real-world forms contain latent state dependencies. Selecting an option can reveal new mandatory inputs, trigger debounced asynchronous validation, or invalidate previously filled data. When an agent cannot observe what it cannot see, failure is guaranteed."

---

### Part 2: The Solution: Active State-Effect Discovery (0:28 - 0:58)

**Visual Cues (0:28 - 0:42):**
- Clean architectural diagram appears showing the ASD Engine loop:
  `Observe -> Hypothesize (Amazon Bedrock) -> Safe Probe -> Measure State Delta -> Infer Causal Edge -> Update Behavioral Graph -> Execute`.
- The diagram highlights the empirical graph updating in real time.

**Voiceover (0:28 - 0:42):**
> "FormPilot solves this problem through Active State-Effect Discovery, or ASD. Rather than assuming static form state, FormPilot treats the dynamic webpage as an empirical system to be explored safely before committing destructive actions."

**Visual Cues (0:42 - 0:58):**
- Split view shows Amazon Bedrock (Claude 3.5 Sonnet / Converse API) generating semantic priors and safe hypotheses, while the ASD engine verifies them physically in a headless Playwright runtime.
- Emphasize atomic rollback: the agent explores option values, measures the exact DOM delta, and restores the original baseline state without leaving dirty form inputs.

**Voiceover (0:42 - 0:58):**
> "Using Amazon Bedrock to generate semantic prior hypotheses, the ASD engine executes atomic exploration probes with verified baseline restoration. It measures the physical DOM delta, discovers latent dependencies, and registers verified causal edges in an empirical graph."

---

### Part 3: Live Product Demo (0:58 - 1:58)

**Visual Cues (0:58 - 1:12):**
- Switch to live recording of FormPilot Product Mode at `http://127.0.0.1:8000/`.
- Target URL is entered: `http://127.0.0.1:8000/forms/d1_01_grant_scholarship.html`.
- Natural Language Instruction is pasted:  
  `"Complete this scholarship application for Dr. Robert Chen from Stanford University using lab grant code LAB-992."`
- The user clicks **Execute FormPilot**.

**Voiceover (0:58 - 1:15):**
> "Here is FormPilot running in Product Mode on a live URL. We provide a natural language goal: 'Complete this scholarship application for Dr. Robert Chen from Stanford University using lab grant code LAB-992'. We trigger the autofill workflow."

**Visual Cues (1:12 - 1:32):**
- Beside the web interface, the live Playwright browser window is visible side-by-side.
- The UI Activity Stream shows:
  1. `inspect_url` (Safe URL verified, target category identified)
  2. `inspect_form` (6 baseline controls extracted)
  3. `interpret_task` (Bedrock extracts: full name, email, institution, track, grant code)
  4. `generate_probe` & `execute_safe_probe` on `academic_track`
- In the browser, the dropdown selects "Institutional", detects the reveal of `#grant_code_container`, and records the causal edge: `academic_track == 'institutional' -> reveals grant_code`.

**Voiceover (1:15 - 1:35):**
> "FormPilot inspects the URL, parses the user goal via Amazon Bedrock, and identifies that the grant code has no visible matching target field. The agent immediately initiates a safe probe on the academic track dropdown. Upon selecting Institutional, the DOM mutates to reveal the grant code input container."

**Visual Cues (1:32 - 1:48):**
- The live browser fills:
  - `full_name`: "Dr. Robert Chen"
  - `email`: "robert.chen@stanford.edu"
  - `institution`: "Stanford University"
  - `academic_track`: "institutional"
  - `grant_code`: "LAB-992"
- Every field fill is followed by an affirmative DOM verification check.
- The UI transitions to the **Pre-Submission Review Gate**.
- A verification modal displays exact proposed values, field targets, and discovered dependencies.

**Voiceover (1:35 - 1:48):**
> "With the dependency mapped, FormPilot executes native element dispatches and verifies every value in the live DOM. Before submitting, the agent halts at a pre-submission review gate, presenting the discovered evidence card for human verification."

**Visual Cues (1:48 - 1:58):**
- User clicks **Confirm & Submit** (or confirms via simulated Alexa intent).
- The form submits. The live browser displays the green confirmation banner: `"Application submitted successfully for Dr. Robert Chen! Grant Code LAB-992 verified."`
- The FormPilot workspace marks the task: `COMPLETED (Verified in Live DOM)`.

**Voiceover (1:48 - 1:58):**
> "Upon confirmation, FormPilot submits the form and verifies the live success banner in the Document Object Model. The task is completed with end-to-end evidence."

---

### Part 4: Amazon Bedrock & MCP 2025-11-25 Runtime (1:58 - 2:38)

**Visual Cues (1:58 - 2:18):**
- Terminal window displays running Uvicorn server and the official `@modelcontextprotocol/sdk` client script executing:  
  `node scripts/run_mcp_inspector_client.js`
- JSON-RPC 2.0 handshake completes via Streamable HTTP (`POST /mcp`).
- Output shows:
  - Protocol Version: `2025-11-25`
  - Transport: Streamable HTTP (`POST /mcp` + `mcp-session-id` session header)
  - 12 Canonical Tools discovered (`inspect_url`, `inspect_form`, `interpret_task`, `map_task_to_fields`, `generate_probe`, `execute_safe_probe`, `observe_state_delta`, `confirm_effect`, `fill_field`, `validate_form`, `request_submission_confirmation`, `submit_form`).

**Voiceover (1:58 - 2:20):**
> "FormPilot exposes its entire capability suite through a self-hosted Model Context Protocol server adhering strictly to the MCP 2025-11-25 specification over Streamable HTTP. Tested with the official MCP TypeScript SDK, all twelve canonical tools are dynamically discoverable and invocable by MCP hosts."

**Visual Cues (2:18 - 2:38):**
- Screen shows Alexa+ Simulated Mode in the web interface and the standalone Alexa runner:  
  `python scripts/demo_alexa_mcp.py`
- Visual card shows: `Amazon Bedrock Runtime (us-east-1)` + `Latency: 25.96 ms (Transport p50)`.
- Diagram illustrates session isolation: Session A (D1) and Session B (D2) execute simultaneously with zero cross-context contamination.

**Voiceover (2:20 - 2:38):**
> "For the Alexa+ track, FormPilot provides conversational intent adapters that translate natural voice commands into structured MCP tool calls. Amazon Bedrock powers task interpretation and hypothesis generation, backed by strict session isolation across concurrent browser contexts."

---

### Part 5: Benchmark Evaluation & Hackathon Summary (2:38 - 2:50)

**Visual Cues (2:38 - 2:50):**
- Slide displays the empirical benchmark results from DynamicFormBench (150 trials):
  - Baseline LLM (Zero-shot React): **12.0%** Task Completion Rate
  - FormPilot ASD-Agent: **100.0%** Task Completion Rate
  - Latency: Pure transport p50 = **25.96 ms**, End-to-end DOM p50 = **442.97 ms**
- Lower third displays:  
  `Pytest Suite: 166 Passing Tests (0 Failures) | Protocol: MCP 2025-11-25 Streamable HTTP | AWS Bedrock: Integrated`

**Voiceover (2:38 - 2:50):**
> "Across 150 trials on DynamicFormBench, FormPilot elevates completion rates on complex dynamic forms from 12% to 100%. With 166 verified automated tests, FormPilot bridges conversational voice agents and complex web workflows."

---

## Production Checklist for Recording

1. **Resolution:** 1080p (1920x1080) at 60 FPS or 30 FPS.
2. **Audio:** Clean microphone recording, no background music, no synthetic robot voice.
3. **Pacing:** Strict adherence to 2m 50s; do not exceed 3 minutes.
4. **Browser State:** Playwright headed window visible during Part 3 showing real typing and select mutations.
5. **No AI Slop:** Ensure no em dashes appear on slides, captions, or logs.

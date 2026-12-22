# FormPilot: Canonical Hackathon Demo Video Script

**Target Duration:** 2 minutes 45 seconds (Hackathon limit: 3 minutes)  
**Primary Scenario:** D1 Academic Research Grant Application (`/forms/d1_01_grant_scholarship.html`)  
**Product Story:** The agent encounters a hidden required field, safely discovers the trigger via active probing without human intervention, validates the live DOM, presents a confirmation gate, and completes submission.  
**Strict Anti-Slop Rule:** Zero em dash characters across all text. Purely factual, evidence-oriented narration.

---

## Script Overview & Timing

| Timestamp | Phase | Primary Screen Action | Voiceover Focus |
|:---|:---|:---|:---|
| **0:00 - 0:25** | The Problem | Split screen: Traditional agent failing on dynamic form | Why static DOM scraping fails when forms reveal hidden inputs |
| **0:25 - 0:50** | What FormPilot Does | FormPilot UI overview + Task input | Direct autofill + Active State Discovery only when blocked |
| **0:50 - 1:35** | Live Discovery Demo | Live Playwright execution + D1 form | Safe probing on Academic Track reveals mandatory Grant Code |
| **1:35 - 2:05** | Autofill & Verification | Live DOM typing + Pre-submission gate | Post-fill DOM verification and human-in-the-loop review gate |
| **2:05 - 2:30** | MCP & Amazon Bedrock | Terminal trace + Official MCP client | Spec 2025-11-25 over Streamable HTTP + Bedrock Converse API |
| **2:30 - 2:45** | Benchmark & Conclusion | Empirical benchmark table | 100% completion on 150 trials vs 12% baseline. 166 verified tests |

---

## Detailed Second-by-Second Shot Script

### 1. The Problem: Latent State in Dynamic Web Forms (0:00 - 0:25)

- **Timestamp:** 0:00 - 0:12  
  **Screen Focus:** Dynamic form in browser (`/forms/d1_01_grant_scholarship.html`).  
  **UI Action:** Reviewer sees an applicant form with three initial fields: Full Name, Institution, Academic Track.  
  **Narration:**  
  "Most web agents assume web forms are static. They inspect the page once, map visible inputs, and press submit. But modern web forms are dynamic applications."

- **Timestamp:** 0:12 - 0:25  
  **Screen Focus:** Highlighting the missing target. A static script attempts to fill "Grant Code LAB-992", but the field does not exist in the DOM yet.  
  **UI Action:** Alert banner shows: "Error: Target input #grant_code not found in DOM".  
  **Narration:**  
  "In this scholarship application, selecting Postdoctoral Research dynamically unlocks a required Institutional Grant Code. When an agent cannot observe what is hidden, blind execution fails."

---

### 2. The Solution: FormPilot Architecture (0:25 - 0:50)

- **Timestamp:** 0:25 - 0:38  
  **Screen Focus:** FormPilot Product Mode at `http://127.0.0.1:8000/`.  
  **UI Action:** Camera shows the clean two-pane layout: Live Form Viewport on the left (60%), Agent Discovery Workbench on the right (40%). Top inputs show Target URL and Natural Language Task.  
  **Narration:**  
  "FormPilot solves this with Active State-Effect Discovery. It attempts direct autofill first. When an unsatisfied goal requires an unrevealed field, it safely probes the form to discover latent dependencies."

- **Timestamp:** 0:38 - 0:50  
  **Screen Focus:** Cursor clicks preset: "Grant Application" or pastes prompt:  
  `Complete this scholarship application for Dr. Robert Chen from Stanford using lab grant code LAB-992.`  
  **UI Action:** Clicks "Start FormPilot". Status badge transitions from `READY` to `RUNNING`.  
  **Narration:**  
  "We provide a URL and a plain English goal: 'Complete this scholarship application for Dr. Robert Chen from Stanford using lab grant code LAB-992'. We start the agent."

---

### 3. Live Discovery: The Scientific Probe Loop (0:50 - 1:35)

- **Timestamp:** 0:50 - 1:05  
  **Screen Focus:** Live Form Viewport side-by-side with Agent Activity stream.  
  **UI Action:** Activity stream logs:  
  - `INSPECT`: 3 visible fields extracted (`applicant_name`, `institution`, `academic_track`).  
  - `TASK`: Parsed entities: Name = Dr. Robert Chen, Institution = Stanford, Grant Code = LAB-992.  
  - `GOAL`: Unfulfilled goal detected: `grant_code` has no matching visible field.  
  **Narration:**  
  "FormPilot inspects the DOM and parses the task. It detects that the grant code has no visible destination on the page. Instead of hallucinating or aborting, FormPilot activates state discovery."

- **Timestamp:** 1:05 - 1:20  
  **Screen Focus:** The dropdown `#academic_track` in the live viewport.  
  **UI Action:**  
  The agent selects "Postdoctoral Research". The browser executes client-side JavaScript. The container `#grant_code_container` transitions from `display: none` to visible. The ASD engine measures the DOM delta (+1 field revealed) and immediately restores baseline to verify stability.  
  **Narration:**  
  "Using semantic priors from Amazon Bedrock, FormPilot executes a safe probe on the Academic Track selector. Selecting Postdoctoral Research mutates the DOM, revealing the required grant code input."

- **Timestamp:** 1:20 - 1:35  
  **Screen Focus:** Workbench card: `WHAT FORMPILOT LEARNED`.  
  **UI Action:** A new green badge appears:  
  `academic_track = "Postdoctoral Research" -> REVEALS -> grant_code`.  
  Activity stream logs: `CONFIRM: Verified causal edge registered in behavioral graph`.  
  **Narration:**  
  "The agent records this verified causal effect in its behavioral graph: Academic Track reveals Grant Code. The dependency was not hardcoded; it was discovered empirically by interacting with the live form."

---

### 4. Autofill, Verification & Confirmation Gate (1:35 - 2:05)

- **Timestamp:** 1:35 - 1:50  
  **Screen Focus:** Live viewport filling fields.  
  **UI Action:** FormPilot replans with the newly discovered field:  
  1. Fills `applicant_name`: "Dr. Robert Chen" (Verified in DOM)  
  2. Fills `institution`: "Stanford University" (Verified in DOM)  
  3. Selects `academic_track`: "Postdoctoral Research" (Verified in DOM)  
  4. Fills revealed `grant_code`: "LAB-992" (Verified in DOM).  
  **Narration:**  
  "FormPilot replans and fills every input using native element dispatches. Crucially, every single field value is confirmed in the live DOM immediately after typing."

- **Timestamp:** 1:50 - 2:05  
  **Screen Focus:** `READY TO SUBMIT` confirmation card at top of workbench.  
  **UI Action:** Card highlights in green:  
  "All required fields completed. 1 workflow dependency verified. Review filled values in viewport before final submission."  
  User clicks "Confirm & Submit". The form submits, and the live success banner appears in the iframe.  
  **Narration:**  
  "Before committing, FormPilot halts at a pre-submission review gate. We inspect the filled form and click Confirm & Submit. The server confirms the live submission banner."

---

### 5. Amazon Bedrock & MCP Protocol Conformance (2:05 - 2:30)

- **Timestamp:** 2:05 - 2:18  
  **Screen Focus:** Split view: Running Uvicorn terminal and Node.js official MCP Inspector client:  
  `node scripts/run_mcp_inspector_client.js`  
  **UI Action:** Terminal prints 8/8 stages passed: Handshake `2025-11-25`, 12 tools discovered, full D1 completion, session isolation, and error sanitization.  
  **Narration:**  
  "Under the hood, FormPilot exposes twelve canonical tools through a self-hosted Model Context Protocol server adhering to specification 2025-11-25 over Streamable HTTP, verified with the official MCP SDK."

- **Timestamp:** 2:18 - 2:30  
  **Screen Focus:** Amazon Bedrock runtime badge & latency metrics card.  
  **UI Action:** Displays Bedrock Converse API connection and pure MCP transport latency of 25.96 ms.  
  **Narration:**  
  "Amazon Bedrock Claude 3.5 Sonnet powers task interpretation and hypothesis generation, while simulated Alexa intent adapters enable voice-driven automation workflows."

---

### 6. Benchmark Validation & Conclusion (2:30 - 2:45)

- **Timestamp:** 2:30 - 2:45  
  **Screen Focus:** DynamicFormBench 150-trial results table and test summary.  
  **UI Action:** Shows 100% completion rate vs 12% baseline across 6 dynamic categories. 166 passing unit and E2E tests.  
  **Narration:**  
  "Across 150 benchmark trials, FormPilot achieves 100% completion on complex dynamic forms where conventional agents achieve only 12%. FormPilot turns dynamic web forms into predictable, reliable automation."

---

## Fallback Contingency Paths

| Step | Potential Glitch | Immediate Fallback Action |
|:---|:---|:---|
| **Step 1 (Form Load)** | Target iframe slow to render | Refresh page or click the "Grant Application" preset pill to reload the iframe source. |
| **Step 2 (Bedrock Timeout)** | AWS network hiccup | FormPilot automatically engages verified semantic prior fallback without interrupting the run. |
| **Step 3 (WebSocket Disconnect)** | Port conflict | The UI displays reconnection notice; click "Start FormPilot" to re-initialize session. |
| **Step 4 (Submission Gate)** | User clicks early | Auto-submit mode can be checked in options bar to bypass manual confirmation click. |

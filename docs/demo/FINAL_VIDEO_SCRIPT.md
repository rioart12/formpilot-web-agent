# FormPilot: Official Hackathon Final Demo Video Script

**Target Duration:** 2 minutes 40 seconds (160 seconds)
**Resolution:** 1920x1080 Full HD (16:9)
**Form Under Test:** D1 Scholarship Grant Application (`/forms/d1_01_grant_scholarship.html`)
**Anti-Slop Compliance:** Zero em dashes across all narration, captions, and script text. Purely factual technical narrative.

---

## Shot-by-Shot Script and Narration

### Shot 01: The Problem of Dynamic Forms
- **Timestamp:** 0:00 - 0:10 (Duration: 10s)
- **Visual:** Browser showing the raw scholarship grant form. Three fields visible: Applicant Name, Institution, Academic Track. No grant code input is visible.
- **On-Screen Text:** The Dynamic Form Problem: Hidden Conditional Inputs
- **Voiceover Narration:**
  "Standard web agents fail on modern web forms because inputs are frequently conditional. In this scholarship application, the required grant code input does not exist in the initial DOM."

### Shot 02: URL and Natural Task Entry
- **Timestamp:** 0:10 - 0:24 (Duration: 14s)
- **Visual:** FormPilot Product Mode workspace at 1920x1080. Natural typing into Target URL (`/forms/d1_01_grant_scholarship.html`) and Task Instruction: "Complete this grant application for Dr. Robert Chen at Stanford using grant code LAB-992." No template buttons are clicked.
- **On-Screen Text:** URL + Natural Language Task Input (Zero Template Dependency)
- **Voiceover Narration:**
  "FormPilot requires only a target URL and a natural language instruction. No templates or presets are used. The execution context is derived entirely from the prompt and the live page."

### Shot 03: Live DOM Inspection
- **Timestamp:** 0:24 - 0:36 (Duration: 12s)
- **Visual:** User clicks Start FormPilot. Status transitions to RUNNING. Activity log records `inspect_form`. Viewport displays the rendered form.
- **On-Screen Text:** MCP Tool: `inspect_form` (DOM Structure Extraction)
- **Voiceover Narration:**
  "FormPilot begins by inspecting the live DOM. It catalogs visible interactive elements: Applicant Name, Institution, and Academic Track, mapping semantic attributes directly from the page."

### Shot 04: Missing Target Detection
- **Timestamp:** 0:36 - 0:48 (Duration: 12s)
- **Visual:** Activity stream records `map_task_to_fields`. Unfulfilled goal identified: grant code LAB-992 has no corresponding visible field in the current DOM.
- **On-Screen Text:** Unfulfilled Goal: `grant_code` Target Missing in Initial DOM
- **Voiceover Narration:**
  "The task interpreter extracts the entity LAB-992, but field mapping detects that no grant code input is visible. Direct autofill cannot proceed safely without guessing or failing."

### Shot 05: Safe Probe Selection
- **Timestamp:** 0:48 - 1:02 (Duration: 14s)
- **Visual:** Status transitions to DISCOVER. Activity log records `generate_probe` and `execute_safe_probe`. The Academic Track dropdown is isolated as the candidate trigger.
- **On-Screen Text:** Active State-Effect Discovery: Non-Destructive Probe Generation
- **Voiceover Narration:**
  "Instead of hallucinating or halting, FormPilot activates Active State-Effect Discovery. It identifies the Academic Track selector as a candidate trigger and dispatches an atomic, non-destructive probe."

### Shot 06: Live DOM Mutation Observation
- **Timestamp:** 1:02 - 1:16 (Duration: 14s)
- **Visual:** The agent selects Postdoctoral Research in the live viewport. The container `#grant_code_group` appears. Activity log records `observe_state_delta` (+1 revealed input).
- **On-Screen Text:** Observed State Delta: Dynamic Field `#grant_code` Revealed
- **Voiceover Narration:**
  "Selecting Postdoctoral Research mutates the DOM. FormPilot captures the state delta: a new required input for Grant Code has appeared on the page."

### Shot 07: Verified State Effect
- **Timestamp:** 1:16 - 1:28 (Duration: 12s)
- **Visual:** Triad Evidence Drawer shows: Hypothesis, Mutation Delta, and Confirmed Effect. A card appears in What FormPilot Learned: `academic_track = Postdoctoral Research -> REVEALS -> grant_code`.
- **On-Screen Text:** Causal Graph Update: Verified State Effect Confirmed
- **Voiceover Narration:**
  "The agent verifies the state effect and records the causal edge in its behavioral graph. The dependency was discovered empirically through interaction, not hardcoded rules."

### Shot 08: Dynamic Re-planning and Autofill
- **Timestamp:** 1:28 - 1:42 (Duration: 14s)
- **Visual:** FormPilot replans with the expanded schema. The live form inputs fill in sequence: Dr. Robert Chen, Stanford, Postdoctoral Research, and LAB-992.
- **On-Screen Text:** Execution Phase: Dynamic Re-plan & Native DOM Dispatch
- **Voiceover Narration:**
  "With the schema expanded, FormPilot replans execution. It populates all four inputs using native element dispatches, verifying the value of each field directly in the browser DOM."

### Shot 09: Form Validation
- **Timestamp:** 1:42 - 1:54 (Duration: 12s)
- **Visual:** Status transitions to VALIDATE. Activity log records `validate_form`. Zero validation errors detected across all four fields.
- **On-Screen Text:** MCP Tool: `validate_form` (Zero Validation Errors)
- **Voiceover Narration:**
  "Before touching submission controls, FormPilot executes comprehensive client-side validation. All constraints are verified: zero missing fields, zero syntax rejections."

### Shot 10: Human Confirmation Gate
- **Timestamp:** 1:54 - 2:06 (Duration: 12s)
- **Visual:** Status transitions to READY TO SUBMIT. Submission Confirmation card appears with a complete summary of actions and discovered dependencies.
- **On-Screen Text:** Safety Governance: Pre-Submission Human Confirmation Gate
- **Voiceover Narration:**
  "FormPilot enforces human-in-the-loop governance. It halts at a pre-submission review gate, presenting the discovered dependency and filled values for user confirmation."

### Shot 11: Final Submission and Affirmative Banner
- **Timestamp:** 2:06 - 2:18 (Duration: 12s)
- **Visual:** User clicks Confirm and Submit. The form submits. Green success banner `#submission_status` appears in the viewport: "Application submitted successfully! Reference: SCH-2026-8819". Completion modal appears.
- **On-Screen Text:** Form Submitted: Affirmative Success Banner Observed
- **Voiceover Narration:**
  "Upon user confirmation, FormPilot submits the form. The live viewport displays the affirmative success banner, and the completion modal summarizes the full workflow."

### Shot 12: Simulated Alexa+ Conversational Flow
- **Timestamp:** 2:18 - 2:30 (Duration: 12s)
- **Visual:** Simulated Alexa+ conversational interface. User voice request transforms into an MCP tool dispatch, coordinating state discovery seamlessly.
- **On-Screen Text:** Alexa+ Simulated Conversational Integration
- **Voiceover Narration:**
  "FormPilot integrates with conversational assistants like Alexa+. A single voice request triggers the autonomous discovery loop, executing complex dynamic web interactions behind the scenes."

### Shot 13: Architecture and Benchmark Results
- **Timestamp:** 2:30 - 2:40 (Duration: 10s)
- **Visual:** Technical overview slide: MCP Specification 2025-11-25 over Streamable HTTP, 12 Canonical Tools, 100% completion across 150 benchmark trials vs 12% baseline. 182 verified tests passing.
- **On-Screen Text:** Production Architecture: MCP 2025-11-25 | 100% Benchmark Completion
- **Voiceover Narration:**
  "FormPilot provides twelve canonical tools over Streamable HTTP MCP, achieving 100% completion across 150 dynamic benchmark trials. Turning unpredictable web forms into deterministic automation."

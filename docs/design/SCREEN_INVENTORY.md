# SCREEN INVENTORY: MINIMUM MVP SCREENS (PHASE 12A)

**Product:** FormPilot  
**Phase:** 12A (Design Exploration & UX Research)  
**Status:** MVP Screen Specification  

To prevent feature creep and unnecessary pages, FormPilot defines exactly six functional screens for its initial release.

---

## Screen 1: Home / Task Entry (`/`)

* **Purpose:** Allows the user to initiate an automated form completion session by entering a target URL, selecting or editing a profile, and configuring discovery safety constraints.
* **Entry Condition:** Application launch or completion of a prior task.
* **Key Components:**
  * Target URL input with clipboard paste detection.
  * User profile selector / JSON profile editor.
  * Safety guardrail controls: Maximum Probe Budget (default: 8) and Baseline Restoration verification toggle.
  * Execution Mode Selector: Autonomous Mode vs Interactive Step Approval.
* **Primary Actions:**
  * `Start Automation`: Validates inputs, launches headless Playwright browser session, navigates to `/workspace`.
  * `Load Demo Profile`: Pre-populates benchmark forms and profiles for quick demonstration.
* **Exit Conditions:** Transitions to Screen 2 upon browser navigation.

---

## Screen 2: Active Execution Workspace (`/workspace`)

* **Purpose:** The primary operational interface. Displays the live browser viewport alongside the active Agent Workbench while FormPilot inspects, probes, and fills the form.
* **Entry Condition:** Successfully navigated to target form URL.
* **Key Components:**
  * Live Browser Viewport (60% width) with interactive bounding-box overlays and cursor indicator.
  * Behavioral Graph Card: Real-time list of discovered causal dependency rules.
  * Unfulfilled Goals Card: Highlighting profile fields missing from the current DOM.
  * Chronological Event Stream: Real-time monospace telemetry feed.
  * Execution Controller: Step (`Space`), Pause (`⌘P`), Resume, and Take Control (`⌘T`).
* **Primary Actions:**
  * Pause / Resume autonomous execution.
  * Manually step through the next atomic action.
  * Click "Take Control" to pause automation and directly edit the form.
* **Exit Conditions:**
  * Transitions to Screen 3 when a state-effect discovery event triggers.
  * Transitions to Screen 4 upon affirmative confirmation detection.
  * Transitions to Screen 5 if execution is blocked by a boundary condition.

---

## Screen 3: Discovery Event Drawer / Modal (`/workspace?view=discovery`)

* **Purpose:** Deep-dive inspection of an active discovery event, allowing users to examine the exact DOM delta and causal inference rule.
* **Entry Condition:** Triggered automatically when an exploratory probe reveals a new field, or manually clicked from the Behavioral Graph.
* **Key Components:**
  * Tri-State Epistemic Inspector:
    1. Hypothesis (semantic prior from LLM).
    2. Observed DOM Delta (unified diff of newly added/removed DOM nodes).
    3. Confirmed Rule (`A -> reveals -> B`).
  * Restoration Audit Checkmark: Verifying that the probed control was safely restored to baseline.
* **Primary Actions:**
  * `Inspect Element`: Scrolls browser viewport directly to the affected DOM element.
  * `Approve & Continue`: Resumes execution using the updated behavioral model.
* **Exit Conditions:** Closes drawer/modal and returns to Screen 2.

---

## Screen 4: Completion & Attestation State (`/workspace?status=complete`)

* **Purpose:** Confirms successful submission and provides an exportable behavioral model and audit trail.
* **Entry Condition:** `is_task_complete` detects client-side confirmation banner and zero error banners.
* **Key Components:**
  * Submission Confirmation Card: Displaying confirmation codes, timestamps, and execution summary.
  * Learned Behavioral Model Summary: Complete, exportable DAG of discovered form rules.
  * Audit Attestation: Verifying 0 invariant violations, 100% restoration fidelity, and cryptographic trace hash.
* **Primary Actions:**
  * `Export Behavioral Graph`: Exports learned dependencies as JSON/YAML.
  * `Download Audit Log`: Exports full Playwright action and DOM delta history.
  * `New Task`: Returns to Screen 1.
* **Exit Conditions:** Transitions to Screen 1 upon clicking New Task.

---

## Screen 5: Blocked Action / Human-in-the-Loop Clarification (`/workspace?status=blocked`)

* **Purpose:** Surfaces structural boundary limits (such as Order-2 conjunctive gating or multi-hop restoration limits) where automated atomic probing cannot proceed safely.
* **Entry Condition:** Probe budget exhausted without fulfilling required goals, or unsolvable dependency structure detected.
* **Key Components:**
  * Diagnostic Explanation: Clear explanation of why single-variable probing halted (e.g., dual-condition gating).
  * Candidate Remediation Options:
    1. Authorize combinatorial 2-factor probe.
    2. Manual human selection of prerequisite fields.
    3. Abort task.
* **Primary Actions:**
  * `Authorize Combinatorial Probing`: Increases budget and initiates joint 2-variable probes.
  * `Take Control`: Hands control to the user to make manual selections before resuming.
* **Exit Conditions:** Transitions back to Screen 2 upon resolution, or to Screen 1 upon abort.

---

## Screen 6: Interactive Demo Mode (`/demo`)

* **Purpose:** Pre-packaged, scripted interactive walkthrough designed for presentations, hackathon pitches, and evaluations.
* **Entry Condition:** Selected from Screen 1 or launched with `--demo` CLI flag.
* **Key Components:**
  * Pre-loaded benchmark scenario (`D1_01: Grant Scholarship` or `D4_01: State-Mutating Tier`).
  * Step-by-Step Narrator: Annotated tooltip overlay explaining each stage of the ASD loop:
    * "Step 1: Notice missing Veteran ID."
    * "Step 2: Safe probe executed on citizenship."
    * "Step 3: DOM delta detected (+1 field)."
    * "Step 4: Rule confirmed and added to graph."
    * "Step 5: Topological replanning fills all fields."
  * Interactive speed slider (`0.5x`, `1.0x`, `2.0x`, `Step-by-Step`).
* **Primary Actions:**
  * `Next Step`: Advances the scripted demonstration to the next phase.
  * `Auto-Play`: Plays the complete 10-second demo sequence hands-free.
  * `Switch Scenario`: Toggles between D1 (Prerequisite), D2 (Conflict), and D4 (Threshold).
* **Exit Conditions:** Exits to Screen 1 or Screen 2.

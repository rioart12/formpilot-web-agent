# FormPilot Product Demo Script & Evaluation Walkthrough (Phase 12B.2)

**Product:** FormPilot  
**Core Statement:** "An AI agent that learns how a dynamic form behaves while completing it."  
**Target Scenario:** Academic Research Grant Application (Latent Prerequisite)  
**Audience:** Hackathon Judges, Engineers, Product Reviewers  

---

## 1. The 10-Second Moment of Truth

> "If someone watches FormPilot for 10 seconds, what single visual interaction tells them why this product is different?"

Standard web automation scripts and reactive LLM agents assume they already know how a form behaves. When a required field is hidden behind conditional logic, they fail. FormPilot is different because **it learns the form's state relationships in real time through safe, empirical interaction**.

### The 10-Second Visual Sequence:
1. **0:00 to 0:02 (Missing Target):** The user sees an application requiring a lab grant code (`grant_code`), but the input is physically absent from the initial form.
2. **0:02 to 0:05 (Targeted Safe Probe):** FormPilot selects "Postdoctoral Research" in the Academic Career Track dropdown. A blue focus ring highlights the active control.
3. **0:05 to 0:07 (DOM Delta & Discovery):** The previously missing grant code field suddenly appears with an emerald pulse. Simultaneously, "What FormPilot Learned" updates to show:
   $$\text{Academic Career Track} = \text{"Postdoctoral Research"} \xrightarrow{\text{REVEALS}} \text{Institutional Lab Grant Code}$$
4. **0:07 to 0:08 (Baseline Revert):** The dropdown automatically resets to empty, verifying safe reversibility.
5. **0:08 to 0:10 (Topological Fill):** Using its newly learned rule, FormPilot selects "Postdoctoral Research", enters "LAB-992", and submits the application successfully.

---

## 2. Live Demo Story: Step-by-Step Script

### Phase 1: Launch & Task Context (0:00 to 0:15)
* **Action:** Open `http://localhost:8000/`. The dual-pane workbench displays the live form on the left (60%) and the Agent Discovery Workbench on the right (40%).
* **Presenter Script:**
  > "Welcome to FormPilot. Today, we are completing an Academic Research Grant Application for Dr. Robert Chen. Notice on the left: the form requires an institutional affiliation and an authorized lab grant code. But if you scan the form, there is no input for 'grant code'. Standard agents fail right here because they cannot fill fields that do not exist."

### Phase 2: Autonomous Form Inspection (0:15 to 0:30)
* **Action:** Click **"Start FormPilot"**. Status shifts to `RUNNING`.
* **Presenter Script:**
  > "When I click 'Start FormPilot', FormPilot immediately inspects the live DOM. The agent identifies that the required grant code is missing. FormPilot consults Amazon Bedrock to generate semantic prior hypotheses about which visible controls might reveal it."

### Phase 3: The Discovery Moment & Evidence (0:30 to 0:50)
* **Action:** The live form and workbench update in real time:
  1. FormPilot executes a safe probe on Academic Career Track.
  2. The hidden Institutional Lab Grant Code appears on the form canvas.
  3. "What FormPilot Learned" displays the verified dependency:
     `Academic Career Track ──[REVEALS]──> Institutional Lab Grant Code`.
  4. Click **"View Evidence"** to disclose the Epistemic Triad:
     - Hypothesis (Amber dashed): Prior suggestion.
     - Observed Delta (Cyan solid): Measured before/after DOM mutation (+1 visible control).
     - Confirmed Effect (Emerald solid): Verified state effect.
* **Presenter Script:**
  > "Look at the live form and the workbench. FormPilot tested a safe probe. The missing grant code field appeared on screen. Notice 'What FormPilot Learned': exactly one meaningful dependency was discovered and verified. If we click 'View Evidence', we see the complete scientific trail: hypothesis, measured DOM delta, and confirmed effect."

### Phase 4: Dynamic Replanning & Completion (0:50 to 1:10)
* **Action:** Status shifts to `COMPLETE`. FormPilot fills the discovered grant code ("LAB-992") and submits the application. The clean completion modal confirms successful submission in 4 steps.
* **Presenter Script:**
  > "Now that FormPilot has learned how the form behaves, it automatically replans the completion sequence, enters the required grant code, and submits the form. The modal confirms successful submission with zero manual scripting."

### Phase 5: Developer & Research Mode Access (1:10 to 1:25)
* **Action:** Click **"Developer Mode"** in the top header. The browser navigates to `http://localhost:8000/research`.
* **Presenter Script:**
  > "For research engineers and auditors, FormPilot retains full access to our benchmark harness. At `/research`, evaluators can switch between all 10 benchmark scenarios (D1 through D10), inspect raw behavioral graph edges, and review low-level telemetry."

---

## 3. Key Evaluator FAQs & Talking Points

### Q: "Why not just use an LLM with full-page screenshots?"
* **Answer:** Screenshots only show what is currently on the page. If a field is conditionally rendered by JavaScript, no amount of vision reasoning can see it until an action triggers it. FormPilot is an **active discovery agent**, not a passive screenshot reader.

### Q: "How does FormPilot prevent accidental or destructive actions?"
* **Answer:** FormPilot enforces strict safety constraints:
  1. Only idempotent, non-submitting controls are probed.
  2. Submit buttons, payment buttons, and destructive toggles are strictly prohibited from probing.
  3. Every probe must pass baseline restoration before execution continues.

### Q: "Is this simulated or real?"
* **Answer:** 100% real browser automation. The backend runs Playwright Chromium directly on the DOM. You can see the actual elements mutate and inspect the cryptographically verified session audit.

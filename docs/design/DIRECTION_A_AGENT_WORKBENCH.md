# DIRECTION A: AGENT WORKBENCH (PHASE 12A)

**Concept:** A focused engineering workspace where the live browser form is the primary work surface and the agent's discovered state relationships appear beside it.  
**Characteristics:** Technical, medium-dense, calm, information-oriented, strong typography, minimal decoration.  
**Primary Emphasis:** LIVE FORM + WHAT THE AGENT LEARNED  

---

## 1. Design Thesis

The Agent Workbench treats automated form completion as an interactive engineering task rather than a conversational chat. By placing the live browser viewport directly alongside a structured discovery workspace, the interface eliminates cognitive separation between cause (agent interaction) and effect (DOM mutation). Users retain full visibility into physical form changes while immediately seeing the learned causal dependencies that guide downstream completion.

---

## 2. Primary User Flow

1. **Task Initialization:**
   The user specifies the target URL and provides profile data (or selects an existing profile). The workbench opens with the browser loaded in the left pane and the agent initialized in the right pane.
2. **Form Inspection (Observe):**
   FormPilot scans the initial visible DOM elements, compares them against required profile fields, and detects missing prerequisite fields.
3. **Targeted Probing (Hypothesize & Safe Probe):**
   The agent highlights candidate control elements in the live form. It executes a safe probe (e.g., selecting an option), waits for DOM stabilization, and extracts the physical state delta.
4. **Effect Verification (Verify & Graph Update):**
   The right pane updates immediately: the observed DOM change is converted into a confirmed behavioral rule (`Control -> reveals -> Field`) and added to the Behavioral Graph. The probed control is restored to baseline.
5. **Plan Execution (Replan & Execute):**
   The dynamic replanner computes a valid topological fill sequence using the newly discovered edge. The agent fills visible fields and newly revealed fields sequentially.
6. **Task Completion (Complete):**
   The form is successfully submitted. The workbench displays the submission confirmation banner and provides an exportable summary of discovered dependencies.

---

## 3. Desktop Layout Specification

The desktop layout uses a balanced dual-pane viewport division with a persistent utility top bar:

```
┌──────────────────────────────────────────────────────────────────────────────────────────────────┐
│ [FormPilot]  Target: grants.gov/apply-2026   Status: DISCOVERING (Step 4/10)   [Pause] [Takeover]│
├───────────────────────────────────────────────────────┬──────────────────────────────────────────┤
│ LIVE BROWSER VIEWPORT (60% Width)                     │ AGENT WORKBENCH (40% Width)              │
│                                                       │                                          │
│  Grant Application Portal                             │ ┌─ BEHAVIORAL GRAPH ───────────────────┐ │
│                                                       │ │ Confirmed Rules (3)                  │ │
│  Applicant Full Name: [ Jane Doe            ]         │ │ • citizenship -> reveals -> veteran_id│ │
│                                                       │ │ • entity_type -> requires -> tin_ein │ │
│  Citizenship Status:  [ US Citizen       ▼ ]          │ └──────────────────────────────────────┘ │
│  ┌─────────────────────────────────────────┐          │                                          │
│  │ * Veteran Identification Number         │ <──┐     │ ┌─ ACTIVE STATE DELTA ─────────────────┐ │
│  │   [ VET-8829-X                 ]        │    │     │ │ Target: citizenship_status           │ │
│  └─────────────────────────────────────────┘    │     │ │ Value:  "US Citizen"                 │ │
│  (Newly Revealed Field - Highlighted)           │     │ │ Delta:  +1 visible input (veteran_id)│ │
│                                                 │     │ └──────────────────────────────────────┘ │
│  State / Province:    [ Select State     ▼ ]    │     │                                          │
│                                                 │     │ ┌─ EXECUTION LOG ──────────────────────┐ │
│  [ Submit Application ]                         │     │ │ 09:41:02 [OBSERVE]  3 fields missing │ │
│                                                 │     │ │ 09:41:04 [PROBE]    citizenship_stat │ │
│                                                 └─────┼─│ 09:41:05 [CONFIRM]  reveals:veteran_ │ │
│                                                       │ │ 09:41:06 [REPLAN]   sequence ready   │ │
│                                                       │ └──────────────────────────────────────┘ │
└───────────────────────────────────────────────────────┴──────────────────────────────────────────┘
```

### Major Regions & Hierarchy:
1. **Top Bar (44px height):**
   * Left: Minimal FormPilot wordmark (14px semibold monospace) + current URL pill.
   * Center: Current agent state (`IDLE`, `INSPECTING`, `PROBING`, `FILLING`, `COMPLETE`) with elapsed execution timer.
   * Right: Operational controls: Step (`Space`), Pause (`⌘P`), and "Take Control" manual override.
2. **Left Pane: Live Browser Viewport (60% width):**
   * Renders the interactive Playwright session directly.
   * Interactive elements targeted by the agent receive a 1px solid highlight border.
   * Newly revealed or unlocked elements receive a temporary 600ms emerald pulse indicator.
3. **Right Pane: Agent Workbench (40% width, split vertically into three cards):**
   * **Top Section (35% height): Behavioral Graph View.** Shows discovered causal dependency rules in a clean, compact node-link or grouped rule list.
   * **Middle Section (25% height): State Delta Inspector.** Displays the immediate pre-probe vs post-probe DOM comparison.
   * **Bottom Section (40% height): Chronological Event Stream.** Dense, single-line telemetry log of every executed action, stabilization check, and replanning tick.

---

## 4. Mobile Layout Specification

On mobile viewports (< 768px), horizontal split-screen layouts compress form controls and render both panes unusable. Instead of simply stacking the desktop panels vertically into an endless scroll, Direction A recomposes the interface into a **Persistent Viewport + Swipeable Cognition Drawer**:

```
┌────────────────────────────────────────┐
│ FormPilot   grants.gov   ● PROBING     │
├────────────────────────────────────────┤
│ LIVE BROWSER VIEWPORT (100% Width)     │
│                                        │
│  Grant Application Portal              │
│  Applicant: [ Jane Doe         ]       │
│  Status:    [ US Citizen     ▼ ]       │
│  Veteran ID:[ VET-8829-X       ]       │
│                                        │
├────────────────────────────────────────┤
│ ▲ AGENT COGNITION DRAWER (Peek Bar)    │
│   DISCOVERED: citizenship -> veteran_id│
│ ┌────────────────────────────────────┐ │
│ │ [Graph]  [State Delta]  [Log]      │ │
│ │                                    │ │
│ │ • citizenship -> reveals -> veteran│ │
│ │ • entity_type -> requires -> tin   │ │
│ │                                    │ │
│ │ Active Delta:                      │ │
│ │ Probed "US Citizen" -> +1 field    │ │
│ └────────────────────────────────────┘ │
└────────────────────────────────────────┘
```

### Mobile Hierarchy Rules:
1. **Primary Screen Focus:** The live browser form retains full screen width, allowing natural pinch, zoom, and direct touch interactions.
2. **Cognition Peek Bar (48px height):** Fixed at the bottom of the viewport, showing the latest confirmed causal rule and current agent state.
3. **Expandable Drawer:** Swiping up on the peek bar expands the Cognition Drawer to 65% screen height, revealing tabbed views for:
   * **Discovered Graph:** Compact rule list with tap-to-inspect dependencies.
   * **State Delta:** Before/after element count and field state changes.
   * **Execution Log:** Compact chronological event list with micro-timestamps.
4. **Touch-Friendly Controls:** Step, Pause, and Take Control buttons are anchored in the floating drawer header.

---

## 5. Visual Language

* **Typography:**
  * Primary Interface Font: Inter or system UI font stack (`-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif`).
  * Telemetry, Values & Rules: Monospace font stack (`"JetBrains Mono", "SF Mono", Menlo, Consolas, monospace`) set at 12px / 1.4 line height for maximum legibility of identifiers.
* **Spacing Density:** Strict 4px / 8px grid. Dense padding on list items (`py-1.5 px-3`), 12px gap between major cards.
* **Borders & Corners:**
  * 1px solid borders (`#e2e8f0` in light mode, `#27272a` in dark mode).
  * 4px corner radius on cards, input boxes, and buttons. Zero pill-shaped buttons.
* **Shadows:** Flat elevation model. Zero floating drop shadows. Visual depth is established entirely through border contrast and calibrated surface tones.
* **Color Philosophy:**
  * Foundation: 90% neutral zinc/slate palette (`#ffffff`, `#f8fafc`, `#0f172a`).
  * Functional Accents (strictly applied to semantic state):
    * **Amber (`#f59e0b`):** Unverified Hypothesis / Missing Prerequisite.
    * **Blue (`#2563eb`):** Active Safe Probing / In-Flight Action.
    * **Emerald (`#10b981`):** Verified State Delta / Confirmed Behavioral Edge / Success.
    * **Rose (`#ef4444`):** Blocked Action / Validation Error.

---

## 6. State-Effect Visualization

The transition from hypothesis to confirmed effect is represented through a three-stage progressive verification card:

```
[ STAGE 1: HYPOTHESIS ]
┌─ HYPOTHESIS (LLM Prior) ──────────────────────────────────────────────────┐
│  Suspects control "citizenship_status" reveals required "veteran_id".      │
│  Prior Confidence: High (Semantic Match)                                  │
└───────────────────────────────────────────────────────────────────────────┘
                                   ↓
[ STAGE 2: EMPIRICAL PROBE ]
┌─ SAFE PROBE (Browser Execution) ──────────────────────────────────────────┐
│  Action: selectOption("citizenship_status", "US Citizen")                 │
│  Pre-State:  3 inputs visible, veteran_id absent                          │
│  Post-State: 4 inputs visible, veteran_id present (revealed)              │
│  Restoration: citizenship_status reset to "" [VERIFIED RESTORED]          │
└───────────────────────────────────────────────────────────────────────────┘
                                   ↓
[ STAGE 3: CONFIRMED BEHAVIORAL RULE ]
┌─ CONFIRMED DEPENDENCY RULE ───────────────────────────────────────────────┐
│  citizenship_status = "US Citizen" ──[REVEALS]──> veteran_id              │
│  Empirical Evidence: 1 trial, 0 contradictions, verified DOM mutation     │
│  Added to Behavioral Graph for Topological Replanning                     │
└───────────────────────────────────────────────────────────────────────────┘
```

---

## 7. Execution Timeline

A compact, monospace event stream showing precise operational verb-object syntax:

```
09:41:02.110  [INIT]    Loaded form: grants.gov/apply-2026 (10 visible controls)
09:41:02.340  [INSPECT] Identified 3 unfulfilled profile goals: [veteran_id, tin_ein, service_branch]
09:41:02.500  [HYPO]    Prior match: citizenship_status may gate [veteran_id]
09:41:02.820  [PROBE]   selectOption("citizenship_status", "US Citizen")
09:41:03.010  [STABIL]  DOM mutation stabilized (190ms elapsed, 1 node added)
09:41:03.040  [DELTA]   Observed: input#veteran_id changed from HIDDEN -> VISIBLE
09:41:03.180  [RESTORE] selectOption("citizenship_status", "") -> Baseline verified
09:41:03.220  [CONFIRM] Rule recorded: citizenship_status -> reveals -> veteran_id
09:41:03.350  [REPLAN]  Topological order recalculated: [citizenship_status, veteran_id, ...]
09:41:03.500  [EXECUTE] selectOption("citizenship_status", "US Citizen")
09:41:03.720  [EXECUTE] fillInput("veteran_id", "VET-8829-X")
09:41:04.100  [SUBMIT]  clickButton("submit_btn")
09:41:04.450  [COMPLETE]Confirmation banner observed. Task successful.
```

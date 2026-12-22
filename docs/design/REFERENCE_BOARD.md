# REFERENCE BOARD: ADJACENT INTERFACE PATTERNS (PHASE 12A)

**Product:** FormPilot  
**Phase:** 12A (Design Exploration & UX Research)  
**Status:** Pre-Implementation Architectural Board  

This document analyzes specific interaction and visual patterns from adjacent, high-craft software products. Every entry identifies functional techniques to adopt, mistakes to avoid, and exact translation into FormPilot.

---

## 1. Developer Tools & Debuggers

### Reference 1.1: Playwright Inspector & Chrome DevTools
* **Reference Concept:** Execution stepping and DOM highlight inspector.
* **Useful Interaction Patterns:**
  * **Element Bounding-Box Overlay:** When an automated action targets an element, a crisp, translucent rectangular outline (1px border + 10% opacity fill) indicates the active DOM node.
  * **Step Stepper & Pause Controls:** Unlocks manual inspection by letting the user pause execution, step over the next probe, or resume full autonomous execution.
  * **Event Log with Direct DOM Pinning:** Clicking an action in the log instantly scrolls the browser viewport to that element and flashes its boundary.
* **What Should NOT Be Copied:**
  * Raw DevTools clutter: hundreds of nested tabs, raw HTML source tree views, unstyled console error dumps.
  * Dense multi-window windowing interfaces that detach from the browser context.
* **Translation to FormPilot:**
  * When FormPilot probes a field, the target control in the live viewport receives a transient 1px blue border overlay with an adjacent badge showing `"PROBING..."`.
  * When newly revealed fields appear, they flash with an emerald outline for 600ms, immediately drawing the user's eye to the physical state delta.
  * Execution controls include a prominent Pause / Step / Resume toggle in the workbench header.

---

## 2. Productivity & Engineering Workflow Tools

### Reference 2.1: Linear
* **Reference Concept:** High-density, utilitarian project tracking with keyboard ergonomics and subtle visual hierarchy.
* **Useful Interaction Patterns:**
  * **Muted Neutral Foundation:** Backgrounds built on calibrated slate/zinc neutrals (`#09090b`, `#18181b`, `#27272a` in dark; `#ffffff`, `#f4f4f5`, `#e4e4e7` in light), allowing colored state badges to pop without visual fatigue.
  * **Subtle Structural Borders:** Crisp 1px solid borders (`border-zinc-200` / `border-zinc-800`) separating logical regions without heavy drop shadows.
  * **Single-Line Status Badges:** Compact inline badges combining an icon, a short capitalized verb, and a neutral text label.
* **What Should NOT Be Copied:**
  * Dark-mode-only assumption: Linear's identity is heavily dark-first, whereas FormPilot must adapt to light enterprise forms and varied user environments.
  * Issue-tracking metadata paradigms (assignee avatars, priority flags, sprint cycles) that have no semantic relevance to form completion.
* **Translation to FormPilot:**
  * FormPilot adopts Linear's restrained border philosophy: 1px dividers, 4px corner radii on controls, and flat non-floating cards.
  * The event log uses single-line status rows: micro-timestamp, action type badge (`PROBE`, `RESTORE`, `FILL`, `SUBMIT`), and the affected control identifier in monospace typography.

### Reference 2.2: Raycast
* **Reference Concept:** Command palette speed, action discovery, and instant metadata detail drawers.
* **Useful Interaction Patterns:**
  * **Action Drawer / Detail View:** Selecting any item in a list opens a secondary contextual pane displaying full metadata, timestamps, and parameters without modal disruption.
  * **Keyboard Accelerators:** Primary actions have immediate keyboard shortcuts displayed in muted monospace text (`⌘K`, `Space`, `Esc`).
  * **Progressive Detail Disclosure:** Primary view shows the essential narrative; pressing Enter or clicking expands the full technical trace.
* **What Should NOT Be Copied:**
  * Floating centered command bar overlay that obscures the underlying content.
  * Excessive pill-shaped badges and gradient icons.
* **Translation to FormPilot:**
  * Clicking any event in the execution timeline slides out a compact metadata drawer showing the exact pre-probe DOM state, post-probe DOM state, and the inferred causal rule.
  * Users can pause or step through discovery using standard spacebar and arrow key interactions.

---

## 3. Observability & Distributed Tracing Tools

### Reference 3.1: Dash0 & Honeycomb
* **Reference Concept:** Causal waterfalls and distributed trace span visualization.
* **Useful Interaction Patterns:**
  * **Trace Waterfall Hierarchy:** Visualizing cause-and-effect as a nested cascade where child operations (state extraction, effect inference) are visually indented beneath the parent action (safe probe).
  * **Span Duration & Latency Bars:** Subtle horizontal bars indicating how long each step took (e.g., Playwright dispatch: 42ms, DOM stabilization: 150ms, inference: 4ms).
  * **Structured Attribute Inspection:** Selecting a trace span presents a key-value inspector with explicit type tagging.
* **What Should NOT Be Copied:**
  * Dense flame-graphs and millisecond-level CPU profiling charts that distract from functional task completion.
  * Complex query builders and PromQL/LogQL syntax bars.
* **Translation to FormPilot:**
  * Probing events in the timeline are grouped as a single logical unit:
    ```
    ┌ PROBE: citizenship_status = "US Citizen"
    │ ├ DOM Stabilization (120ms)
    │ ├ State Delta (+2 fields visible)
    │ └ Restored to baseline ("")
    └ CONFIRMED: citizenship_status -> reveals -> veteran_id
    ```
  * This hierarchical grouping ensures the user sees that exploration was safely self-contained and restored.

---

## 4. Browser Side Panels & Companion Workspaces

### Reference 4.1: Arc Browser (Split View & Boosts)
* **Reference Concept:** Clean side-by-side workspace split with zero viewport clipping.
* **Useful Interaction Patterns:**
  * **Integrated Dual Viewport:** Splitting the display into two distinct panes with a draggable 1px separator, maintaining responsive reflow in both panes.
  * **Visual Context Anchoring:** The companion pane clearly indicates which URL and page title it is currently attached to.
  * **Persistent Status Header:** A slim top bar showing connection status, runtime mode, and quick actions.
* **What Should NOT Be Copied:**
  * Playful, colorful consumer-oriented custom branding that clashes with enterprise forms.
  * Heavy vertical tab sidebars that consume excessive horizontal screen space.
* **Translation to FormPilot:**
  * The desktop interface uses a clean 60/40 split pane: 60% dedicated to the live browser viewport and 40% dedicated to the FormPilot Agent Workbench.
  * A unified top navigation bar displays the current form title, page URL, session timer, and agent status indicator (`DISCOVERING`, `PLANNING`, `COMPLETING`).

---

## 5. Agent & Browser Automation Frameworks

### Reference 5.1: Stagehand & Browserbase
* **Reference Concept:** Headless automation observability with live session streaming.
* **Useful Interaction Patterns:**
  * **Live DOM Mirroring:** Streaming the active browser session with minimal latency so the user sees DOM mutations as they occur.
  * **Action Highlighting:** Displaying transient visual pins over input controls when the agent types or clicks.
  * **Human Takeover Mode:** A single-click "Take Control" button that immediately pauses the agent and lets the human user interact directly with the form.
* **What Should NOT Be Copied:**
  * Black-box "magical" execution where the agent's internal reasoning is hidden.
  * Full-screen video stream players with low frame rates and muddy compression artifacts.
* **Translation to FormPilot:**
  * FormPilot integrates an affirmative "Take Control" toggle in the top bar. If a user clicks into the form, FormPilot automatically pauses exploration, absorbs the user's manual input, and updates its internal state model before offering to resume.

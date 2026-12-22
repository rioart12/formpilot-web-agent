# PRODUCT DESIGN RESEARCH: FORMPILOT (PHASE 12A)

**Product:** FormPilot  
**Core Statement:** "An AI agent that learns how a dynamic form behaves while completing it."  
**Phase:** 12A (Design Exploration & UX Research)  
**Status:** Pre-Implementation Specification  

---

## 1. Product Thesis & The Core Discovery Moment

Modern dynamic web forms are state machines disguised as documents. They contain hidden prerequisite fields, mutual exclusions, dynamic select cascades, validation gates, and temporal dependencies. Standard web automation and reactive LLM agents treat forms as static text documents to be filled in a single pass. When faced with hidden conditional requirements, they fail deterministically because the fields they need to fill do not exist in the initial DOM.

FormPilot is fundamentally different. It embodies the Autonomous State-Discovery (ASD) loop:
$$\text{Observe} \to \text{Hypothesize} \to \text{Safe Probe} \to \text{Execute} \to \text{Measure Delta} \to \text{Infer Effect} \to \text{Update Graph} \to \text{Replan} \to \text{Complete}$$

### The 10-Second Moment of Truth
The central challenge of the user experience is to make this specific inflection point immediately legible:
> *"The agent did not know how the form behaved. It safely interacted with the form, observed what changed, learned the relationship, and continued."*

If a user watches FormPilot for 10 seconds, the interaction that communicates its distinctiveness is:
1. **Unfulfilled Goal:** An unresolved profile requirement is flagged (e.g., Veteran ID required, but field is missing).
2. **Targeted Probe:** The agent executes a non-destructive probe on a suspected candidate control (e.g., selects "US Military Veteran").
3. **Delta Flash & Graph Formation:** A subtle, high-contrast DOM highlight shows the newly revealed field while an empirical dependency edge snaps into the behavioral graph (`Military Veteran -> reveals -> Veteran ID`).
4. **Restoration & Exploitation:** The candidate probe reverts to baseline, the replanner calculates the unlock sequence, fills the fields in causal topological order, and successfully completes the form.

---

## 2. Research Categories & Adjacent Interaction Patterns

Rather than copying generic "AI chatbot" interfaces, we analyzed six adjacent product categories to extract functional interaction patterns:

### 2.1 Developer Tools (Chrome DevTools, Postman, VS Code Debugger)
* **Useful Patterns:**
  * Split-pane docking where code/runtime and inspector exist side-by-side.
  * DOM element breadcrumbs and direct DOM node highlighting.
  * Step-over / step-into execution controls allowing users to inspect state changes at each atomic tick.
  * Structured key-value diff inspectors showing exact before/after deltas.
* **Anti-Patterns to Avoid:** Overwhelming clutter, raw unformatted JSON dumps, and complex multi-window configurations unsuitable for task automation.

### 2.2 Browser Side Panels (Arc Boosts, Microsoft Edge Copilot, Chrome Side Panel)
* **Useful Patterns:**
  * Viewport co-presence: the web page retains 70-80% of horizontal screen real estate while the assistant operates in a persistent vertical column.
  * Context-bound viewport scrolling: the panel auto-scrolls to the DOM element currently under inspection.
  * Collapsible drawer behavior for secondary panels.
* **Anti-Patterns to Avoid:** Treating the side panel as a generic conversational chat window; hiding structured state behind text chat bubbles.

### 2.3 Agent / Browser Automation Interfaces (Playwright Inspector, Stagehand, MultiOn)
* **Useful Patterns:**
  * Real-time cursor / click overlays showing the agent's target bounding box.
  * Visual action badges ("CLICK", "FILL", "SELECT") showing exact parameters.
  * Action replay scrubber allowing the user to trace how the current DOM state was reached.
* **Anti-Patterns to Avoid:** Giant blocking modals that obstruct the live form; opaque background execution where the user has no visibility into what the browser is doing.

### 2.4 Observability & Incident Response (Grafana, Datadog, Dash0, Honeycomb)
* **Useful Patterns:**
  * Telemetry stream with synchronized timeline waterfalls.
  * Causal trace linking: clicking an event highlights the corresponding evidence span and state delta.
  * Clear status indicators distinguishing healthy, degraded, or blocked states.
* **Anti-Patterns to Avoid:** Dense multi-dashboard metric grids, decorative charts that provide no operational value, and dark-mode defaults chosen purely for aesthetic trendiness.

### 2.5 Productivity & Command-Palette Tools (Raycast, Linear)
* **Useful Patterns:**
  * Utilitarian density: crisp 1px borders, high-legibility monospace identifiers, compact vertical lists.
  * Keyboard accessibility: every action, inspection drawer, and filter is controllable via keyboard shortcuts.
  * Subtle, non-distracting status dots and concise action summaries.
* **Anti-Patterns to Avoid:** Excessive rounded pill containers, decorative hover glows, and low-contrast grey-on-grey typography.

### 2.6 Enterprise Form-Heavy Applications (Retool, Workday, SAP, Salesforce)
* **Useful Patterns:**
  * Structured form hierarchy: grouping related fields into visible sections.
  * Direct field validation feedback: showing exactly which constraint is unfulfilled.
  * Profile-to-field mapping previews.
* **Anti-Patterns to Avoid:** Cluttered legacy table layouts, tiny unreadable inputs, and rigid modal traps.

---

## 3. Trust UX: The Epistemic Triad

A central failure mode of commercial AI interfaces is epistemic collapsing: presenting an LLM's unverified semantic guess as verified empirical reality. In FormPilot, the interface enforces strict visual and semantic separation between three distinct operational states:

```
[ HYPOTHESIS ]  ──>  [ OBSERVED DELTA ]  ──>  [ CONFIRMED EFFECT ]
Semantic guess        Physical DOM change       Verified graph edge
(Dashed Amber)        (Solid Cyan/Blue)         (Solid Emerald)
```

1. **HYPOTHESIS (Unverified Prior):**
   * Generated by LLM prior knowledge based on field semantics.
   * Visual Treatment: Dashed amber outline, italicized typography, explicit tag `[HYPOTHESIS]`.
   * User Promise: "The agent suspects this relationship, but has not verified it."
2. **OBSERVED DELTA (Empirical Measurement):**
   * Measured by deterministic DOM state extraction following a safe probe.
   * Visual Treatment: Solid blue outline, key-value delta list, explicit tag `[OBSERVED]`.
   * User Promise: "The browser physically changed in this exact way following action $a$."
3. **CONFIRMED EFFECT (Verified Behavioral Rule):**
   * Inferred by deterministic effect inference rules and added to the persistent behavioral graph.
   * Visual Treatment: Solid emerald border, monospace relationship token (`A -> reveals -> B`), explicit tag `[CONFIRMED]`.
   * User Promise: "This causal dependency is mathematically verified and used in replanning."

---

## 4. Comparative Design Matrix

To explore how these principles translate into product architecture, we formulated three distinct conceptual directions:
* **Direction A: Agent Workbench** (Side-by-side engineering workspace)
* **Direction B: Browser Sidecar** (Minimal companion drawer on live browser)
* **Direction C: Investigation Console** (Observability and evidence waterfall)

| Evaluation Criterion | Direction A: Agent Workbench | Direction B: Browser Sidecar | Direction C: Investigation Console |
| :--- | :--- | :--- | :--- |
| **Immediate Comprehension** | **HIGH**: Clean dual-pane division clearly separates form from agent cognition. | **HIGH**: Minimal overlay feels immediately familiar to anyone using browser extensions. | **MEDIUM**: Highly detailed telemetry can initially overwhelm non-technical users. |
| **ASD Visibility** | **HIGH**: Behavioral graph and state delta inspector are prominently positioned beside the form. | **MEDIUM**: Compact drawer limits visual space for displaying multi-node graphs. | **HIGH**: Complete causal trace from hypothesis to delta is front and center. |
| **Form Visibility** | **MEDIUM**: Live form occupies 55-60% of viewport width. | **HIGH**: Live form occupies 75-80% of viewport width with zero obstruction. | **LOW**: Live form is confined to a secondary preview panel (40% width). |
| **Trust / Evidence Clarity** | **HIGH**: Tri-state badges and state deltas are persistently visible. | **MEDIUM**: Deep inspection requires expanding drawer panels or tooltips. | **HIGH**: Granular evidence inspector displays exact DOM mutations and timestamps. |
| **Demo Impact** | **HIGH**: The simultaneous execution of form action and graph edge formation is dramatic and legible. | **MEDIUM**: Compact timeline badges require closer inspection to appreciate. | **HIGH**: Telemetry waterfall and live edge verification look exceptionally rigorous. |
| **Information Density** | **MEDIUM-HIGH**: Balanced, utilitarian layout with comfortable whitespace. | **MEDIUM**: High vertical density within the narrow sidecar drawer. | **HIGH**: Dense observability waterfall displaying multiple telemetry channels. |
| **Mobile Adaptation** | **MEDIUM**: Requires clean split between Viewport tab and Graph tab. | **HIGH**: Translates directly to a bottom sheet over the mobile browser viewport. | **LOW**: Dense waterfall and multi-column evidence require heavy simplification on mobile. |
| **Product Distinctiveness**| **HIGH**: Looks and behaves like a specialized professional developer tool. | **MEDIUM**: Can visually resemble generic copilot browser sidebars if not carefully styled. | **HIGH**: Highly unique investigation aesthetic reminiscent of distributed tracing tools. |
| **AI-Slop Risk** | **LOW**: Clean utilitarian grid with zero decorative gradients or fake terminal tropes. | **MEDIUM**: Risk of collapsing into a generic conversational chatbot window. | **LOW**: Grounded in observability and formal verification patterns. |

---

## 5. Synthesis & Design Decision

Direction A (Agent Workbench) provides the optimal balance of live form interaction and visible state-discovery cognition for the desktop experience. Direction B (Browser Sidecar) provides the ideal mental model for lightweight browser extension workflows and mobile viewports.

The recommended FormPilot design language synthesizes Direction A's structured dual-pane workspace with Direction C's rigorous evidence inspector and Direction B's responsive bottom-sheet ergonomics.

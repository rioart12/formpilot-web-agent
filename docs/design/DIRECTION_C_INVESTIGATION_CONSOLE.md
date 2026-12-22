# DIRECTION C: INVESTIGATION CONSOLE (PHASE 12A)

**Concept:** FormPilot feels like an engineering investigation and observability console. The user sees the full causal evidence chain: Observation → Hypothesis → Evidence → State Effect → Replanning.  
**Characteristics:** Observability-first, causal waterfall, rigorous empirical evidence, high technical precision.  
**Primary Emphasis:** EVIDENCE + STATE TRANSITIONS  

---

## 1. Design Thesis

The Investigation Console treats form completion as a causal discovery and state-transition process. Inspired by distributed tracing, network packet inspection, and formal verification tools, this direction places primary emphasis on the empirical evidence trail: showing exact DOM snapshots before and after each exploratory perturbation, the formal rule inferred from the delta, and the topological replanning steps that follow.

---

## 2. Primary User Flow

1. **Task Ingestion:**
   The user specifies the target form and profile requirements. The console renders a dual-pane workspace with a large Evidence Waterfall on the left and a live Browser Preview on the right.
2. **Structural Baseline (Inspect):**
   FormPilot captures a complete structural snapshot of the initial form ($S_0$), cataloging all visible inputs, options, and submission buttons.
3. **Hypothesis Generation & Safe Probe (Discover):**
   The console generates a formal hypothesis card displaying semantic priors. The agent executes a single-variable perturbation (OFAT probe), capturing the intermediate DOM state ($S_1$).
4. **State-Delta Differential (Verify):**
   The console displays a side-by-side or unified diff of $S_0$ vs $S_1$, highlighting exact attribute changes (`style.display: none -> block`, `disabled: true -> false`). The rule-based inference engine certifies the confirmed causal edge.
5. **Topological Plan Reconfiguration (Execute):**
   The console updates its live Dependency DAG (Directed Acyclic Graph) view and highlights the new execution path. The agent fills the prerequisite and unlocked target fields.
6. **Execution Attestation (Complete):**
   Upon successful submission, the console generates a cryptographically signed execution log and visual dependency audit report certifying 100% policy compliance and zero unverified inputs.

---

## 3. Desktop Layout Specification

```
┌──────────────────────────────────────────────────────────────────────────────────────────────────┐
│ FORMPILOT CONSOLE // SESSION: SES-99182 // TARGET: irs.gov/form-1040-sched-c     [RECORDING ●]  │
├───────────────────────────────────────────────────────┬──────────────────────────────────────────┤
│ CAUSAL EVIDENCE & TRACE WATERFALL (60% Width)         │ LIVE FORM PREVIEW (40% Width)            │
│                                                       │                                          │
│ ┌─ ACTIVE INVESTIGATION TRACE ──────────────────────┐ │  IRS Schedule C Filing Portal            │
│ │ Span: probe_action_03 (duration: 214ms)           │ │                                          │
│ │ Operator: selectOption("entity_type", "LLC")      │ │  Business Name: [ Acme Consulting ]      │
│ ├───────────────────────────────────────────────────┤ │                                          │
│ │ STATE DIFFERENTIAL (S_0 -> S_1)                   │ │  Tax Entity:    [ Single-Member LLC ▼ ]  │
│ │ - <div id="tin_group" class="hidden">             │ │  ┌─────────────────────────────────────┐ │
│ │ + <div id="tin_group" class="visible">            │ │  │ * Employer ID Number (EIN)          │ │
│ │   + <input id="ein_number" required="true">       │ │  │   [ 12-3456789             ]        │ │
│ ├───────────────────────────────────────────────────┤ │  └─────────────────────────────────────┘ │
│ │ FORMAL EFFECT INFERENCE                           │ │  (Mutated Region - Highlighted)        │ │
│ │ Rule: entity_type="LLC" ──[REVEALS]──> ein_number │ │                                          │
│ │ Evidence: 1 DOM insertion, 1 constraint change    │ │  Accounting:    [ Cash Method       ▼ ]  │
│ └───────────────────────────────────────────────────┘ │                                          │
│                                                       │  [ Submit Filing ]                       │
│ ┌─ CAUSAL DEPENDENCY DAG ───────────────────────────┐ │                                          │
│ │ [entity_type] ──(reveals)──> [ein_number]         │ ├──────────────────────────────────────────┤
│ │ [country="US"] ──(options)──> [state_dropdown]    │ │ TELEMETRY METRICS                      │
│ └───────────────────────────────────────────────────┘ │ Probes: 3/8  | Delta F1: 1.00  | Time:4.2s│
│                                                       │ Invariants: 0 violations | Restored: 100%│
│ ┌─ EVENT STREAM (Monospace) ────────────────────────┐ │                                          │
│ │ 09:43:10.02 [STABIL] DOM stabilized in 142ms      │ │ [ Step ]  [ Pause ]  [ Take Control ]    │
│ │ 09:43:10.18 [RESTORE] entity_type reset to ""     │ └──────────────────────────────────────────┘
└───────────────────────────────────────────────────────┴──────────────────────────────────────────┘
```

### Major Regions & Hierarchy:
1. **Top Console Header (42px):**
   * Monospace session ID (`SES-99182`), target URL, recording badge (`● RECORDING`), and export trace button.
2. **Left Column: Causal Evidence Waterfall (60% width):**
   * **Active Trace Card (35% height):** Shows the current in-flight or most recent probe action, execution duration, and target element selector.
   * **DOM State Differential (30% height):** Git-style syntax diff showing newly revealed DOM subtrees (`+` green) and removed/hidden nodes (`-` red).
   * **Causal Dependency DAG (20% height):** Compact visual graph showing all confirmed causal edges and their dependency classes.
   * **Chronological Event Stream (15% height):** High-precision microsecond telemetry feed.
3. **Right Column: Live Form & Telemetry Inspector (40% width):**
   * **Live Browser Mirror:** Scaled, interactive viewport displaying the live form.
   * **Telemetry & Invariant Box:** Real-time counters showing probe cost, budget remaining, discovery F1, restoration fidelity (100%), and zero invariant violations.
   * **Execution Control Bar:** Step, Pause, and Human-in-the-Loop takeover controls.

---

## 4. Mobile Layout Specification

Direction C adapts to mobile via a **Split-View Evidence Inspector**:

```
┌────────────────────────────────────────┐
│ FP-CONSOLE  SES-99182        ● REC     │
├────────────────────────────────────────┤
│ [Trace View]   [Live Form]   [DAG]     │
├────────────────────────────────────────┤
│ ACTIVE TRACE: probe_action_03          │
│ Target: selectOption("entity_type")    │
│ Duration: 214ms                        │
├────────────────────────────────────────┤
│ STATE DELTA (Diff View):               │
│ - #tin_group [hidden]                  │
│ + #tin_group [visible]                 │
│   + input#ein_number [required]        │
├────────────────────────────────────────┤
│ INFERRED CAUSAL RULE:                  │
│ entity_type="LLC"                      │
│   └──[REVEALS]──> ein_number           │
├────────────────────────────────────────┤
│ ▼ LIVE FORM PEEK                       │
│   [Acme Consulting] [LLC] [12-3456789] │
└────────────────────────────────────────┘
```

### Mobile Hierarchy Rules:
1. **Segmented Top Control:** Allows switching between `[Trace View]`, `[Live Form]`, and `[DAG View]` with swipe gestures.
2. **Evidence Cards:** Visualized as collapsible cards focusing on the active state delta and inferred rule.
3. **Live Form Peek Bar:** Pinned at the bottom, providing a preview thumbnail or quick tap to jump directly to the live form.

---

## 5. Visual Language

* **Typography:**
  * Primary Interface & Data: High-legibility technical font (`JetBrains Mono` or `SF Mono`) used for all code, selectors, diffs, and rules.
  * Structural Headings: Crisp sans-serif (`Inter`, 12px-14px uppercase bold).
* **Spacing Density:** Maximum functional density. Compact 4px grid, tight card borders, minimal empty margins.
* **Borders & Corners:**
  * 1px solid borders (`#e4e4e7` in light mode, `#27272a` in dark mode).
  * 2px-3px subtle corner radii. Strictly non-rounded, sharp utilitarian aesthetic.
* **Shadows:** Zero shadows. Pure flat planar hierarchy.
* **Color Philosophy:**
  * Background: Slate/Zinc foundation (`#09090b` dark, `#fafafa` light).
  * Functional Diff & State Accents:
    * **Emerald (`#22c55e`):** Added DOM nodes (`+`), confirmed causal edges.
    * **Rose (`#ef4444`):** Removed DOM nodes (`-`), blocked actions.
    * **Amber (`#f59e0b`):** Unverified hypotheses, warning flags.
    * **Cyan (`#06b6d4`):** Active network/DOM stabilization probes.

---

## 6. State-Effect Visualization

Formatted as a formal state-differential transition block:

```
┌─ CAUSAL TRANSITION RECORD ────────────────────────────────────────────────┐
│                                                                           │
│  T_0 (BASELINE DOM STATE):                                                │
│  visible_fields = ["biz_name", "entity_type", "accounting_method"]        │
│                                                                           │
│  T_1 (PERTURBATION APPLIED):                                              │
│  action = selectOption("entity_type", "LLC")                              │
│                                                                           │
│  T_2 (STABILIZED DELTA):                                                  │
│  Δ_visible = ["ein_number"]                                               │
│  Δ_required = ["ein_number"]                                              │
│                                                                           │
│  T_3 (CONFIRMED BEHAVIORAL RULE):                                         │
│  ASSERT: entity_type("LLC") ──[REVEALS, REQUIRES]──> ein_number           │
│                                                                           │
│  T_4 (BASELINE RESTORATION):                                              │
│  action = selectOption("entity_type", "") ──> Baseline Verified (Δ = ∅)   │
│                                                                           │
└───────────────────────────────────────────────────────────────────────────┘
```

---

## 7. Execution Timeline

Detailed microsecond telemetry waterfall trace:

```
09:43:10.002  [ACQUIRE]    Acquired candidate probe: (entity_type, "LLC")
09:43:10.045  [DISPATCH]   Playwright selectOption dispatched to DOM
09:43:10.187  [STABILIZE]  DOM mutation listener quiescent (142ms elapsed)
09:43:10.192  [EXTRACT]    State differential computed: +1 element, 0 removed
09:43:10.198  [INFER]      Rule matched: REVEALS(entity_type, ein_number)
09:43:10.254  [RESTORE]    Restoration dispatched: (entity_type, "")
09:43:10.312  [AUDIT]      Post-restoration delta verified: empty (100% clean)
09:43:10.320  [GRAPH_ADD]  Edge committed to BehavioralGraph (v_id: E_03)
09:43:10.345  [REPLAN]     Topological sort updated: cost=3 steps, feasible=true
```

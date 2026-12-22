# DIAGNOSTIC ANALYSIS: MULTI-HOP LATENT DEPENDENCY FAILURE (FORM D3_01)

**Date:** 2026-09-21  
**Auditor:** Adversarial Experimental Reviewer  
**Subject:** Trace Reconstruction & Mechanism Failure on Form D3_01  
**Scope:** `dynamic_form_bench/environments/forms/repaired/d3_01_multihop_customs.html`, `asd_agent/agents/asd_agent.py`

---

## 1. Problem Statement

In the Phase 11.5 smoke experiment on repaired forms D1–D6, `FullASD` achieved an 83.3% Task Success Rate (5 of 6 tasks solved). The sole failure occurred on **`D3_01` (Multi-Hop Latent Dependency)**:

```text
Form=D3_01 | Variant=FullASD | Success=False | Steps=7 | Probes=6 | F1=0.286
```

FullASD discovered the first hop with 100% precision, but failed to complete the form, terminating with `no_feasible_plan: true`.

---

## 2. Step-by-Step Failure Reconstruction

### Step 0: Initial State ($S_0$)
* **Visible Controls:**
  * `#shipper_name` (Text input, empty)
  * `#cargo_class` (Dropdown select, options: `["", "Standard Freight", "Perishable Produce", "Hazardous Materials"]`)
  * `#submit_btn` (Button)
* **Hidden Controls (Latent):**
  * `#chemical_category` (`display: none`)
  * `#hazmat_license` (`display: none`)
* **User Profile:** `{"shipper_name": "Apex Logistics", "hazmat_license": "HAZ-8834"}`
* **Target Goal:** Fill `shipper_name` and `hazmat_license`, then submit.

### Step 1: Hop-1 Probe Execution & Restoration
* **Selected Probe Action:** `select cargo_class = "Hazardous Materials"`
* **DOM State During Probe ($S_{\text{probe}, 1}$):**
  * `#cargo_class` value becomes `"Hazardous Materials"`.
  * `#chem_group` container transitions from `display: none` to `display: block`.
  * `#chemical_category` becomes visible and interactive.
* **Inferred Effect:**
  $$\text{cargo\_class} = \text{"Hazardous Materials"} \xrightarrow{\text{REVEALS}} \text{chemical\_category}$$
  * Recorded into Behavioral Graph with evidence level $\ge 1$ and confidence $1.0$.
* **Mandatory State Restoration ($S_{\text{restored}, 1}$):**
  * `ActionExecutor.execute_and_restore` executes rollback: `select cargo_class = ""`
  * `#cargo_class` returns to `""`.
  * **Critical Event:** The JavaScript change listener on `#cargo_class` detects that value is not `"Hazardous Materials"`, so it executes:
    ```javascript
    cgroup.style.display = 'none';
    cchem.value = '';
    ```
  * `#chemical_category` is hidden again in the DOM.

### Step 2: Downstream Candidate Generation Under Restored State
* **Current DOM State ($S_1$):** Exactly identical to $S_0$.
* **Candidate Generator (`generate_safe_candidate_actions`):**
  * Inspects currently visible DOM elements.
  * Visible elements: `shipper_name`, `cargo_class`.
  * `#chemical_category` is **NOT visible** in the DOM.
  * Therefore, the candidate generator **cannot propose any action on `chemical_category`**.
* **Probe Selector Behavior:**
  * Because `chemical_category` cannot be targeted, the selector generates candidates only for visible fields.
  * Steps 2 and 3 probe alternative options of `cargo_class`: `"Perishable Produce"` and `"Standard Freight"` (both yield `NO_EFFECT`).
  * Steps 4 and 5 probe filling `shipper_name` with `"Apex Logistics"`.
  * Probe budget ($N=6$) is exhausted.

### Step 3: Transition to Execution Phase
* ASD transitions to execution mode.
* It fills `shipper_name = "Apex Logistics"`.
* Goal tracker notes that `hazmat_license` is still unrevealed (`blocked_goals = ["hazmat_license"]`).
* Dynamic replanner inspects the behavioral graph:
  * Graph contains: `cargo_class = "Hazardous Materials"` $\to$ `REVEALS` $\to$ `chemical_category`.
  * Graph does **NOT** contain any edge revealing `hazmat_license`.
  * Path search from current state to `hazmat_license` finds no feasible path.
* Agent executes `noop`, records `no_feasible_plan: true`, and terminates without submitting.

---

## 3. Causal Diagnosis: Aggressive Restoration vs Multi-Hop Discovery

### The Core Conflict
Active interventional discovery has two competing requirements:
1. **Safety & Non-Destructive Probing (Single-Hop):** To prevent irreversible corruption of form state and unearned state carryover, each probe must be restored to baseline ($S_{\text{restored}} \equiv S_0$).
2. **Compositional Exploration (Multi-Hop):** In a cascading dependency ($A \to B \to C$), discovering the transition $B \to C$ is physically impossible from state $S_0$ because control $B$ only exists in the context where $A$ has occurred.

### Is Multi-Hop Discovery Fundamentally Incompatible with Probe Restoration?
**NO.** The current implementation is simply **too aggressive**: it enforces immediate restoration to the root initial state ($S_0$) after every single atomic action, without allowing the agent to enter a **Scoped Discovery Context**.

The agent learned that $A$ produces context $S_A$ (where $B$ exists). But instead of using that empirical knowledge to instantiate context $S_A$ when exploring $B$, the candidate generator only looks at the immediate ungrounded DOM at step $t$.

---

## 4. Design of Minimal Scoped Discovery Context (Phase 12 Architecture)

To support multi-hop discovery without allowing uncontrolled state mutation, we specify the **Scoped Discovery Context** protocol:

### Formal Specification

1. **Root Baseline ($S_{\text{root}}$):**
   The pristine state of the form before any exploration began.
2. **Context Stack ($\mathcal{K}$):**
   A stack of confirmed prerequisite actions $[a_1, a_2, \dots, a_k]$ that establish the context for exploring level $k+1$.
   * Every action $a_i$ in $\mathcal{K}$ must already be backed by an empirical edge in the behavioral graph.
3. **Exploration within Scoped Context:**
   * To explore children of context $\mathcal{K}$, the agent establishes context by applying actions $a_1, \dots, a_k$.
   * A probe action $a_{\text{probe}}$ is executed on a newly exposed control.
   * Observed delta $\Delta O$ is attributed to $a_{\text{probe}}$ in context $\mathcal{K}$.
   * **Scoped Rollback:** The agent rolls back $a_{\text{probe}}$, returning to context $\mathcal{K}$ (not necessarily $S_{\text{root}}$).
4. **Final Rollback to Root:**
   When multi-hop exploration completes, the entire context stack is rolled back in reverse order ($a_k^{-1}, \dots, a_1^{-1}$), restoring the form strictly to $S_{\text{root}}$ before the execution phase begins.
5. **Execution Commitment:**
   During the execution phase, the dynamic replanner computes the full topological path ($a_1 \to a_2 \to \dots \to \text{goal}$) and commits each step deliberately.

### Why This Resolves D3_01
Under this protocol:
1. ASD probes `cargo_class = "Hazardous Materials"`, observes `chemical_category` revealed, and rolls back to verify reversibility. Edge $E_1$ is confirmed.
2. ASD identifies that `hazmat_license` is still blocked. It queries the graph and sees that $E_1$ exposes a new set of candidate controls (`chemical_category`).
3. ASD pushes $E_1$ onto the context stack, selects `cargo_class = "Hazardous Materials"`, and probes `chemical_category = "Class 3 Flammable"`.
4. It observes that `hazmat_license` is revealed! Edge $E_2$ is confirmed.
5. It unwinds the context stack back to $S_{\text{root}}$.
6. The execution planner now holds a complete path ($E_1 \to E_2$), and solves the task in 4 steps.

---

## 5. Conclusion

The D3 failure does not represent a flaw in the hypothesis of empirical discovery. Rather, it exposes an architectural limitation: **flat single-step restoration cannot explore tree-structured or chained dependency spaces.**

This diagnosis converts what appeared to be an experimental failure into a primary theoretical contribution for context-aware multi-hop exploration.

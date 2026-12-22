# ACTION TRAJECTORY REPRODUCIBILITY ANALYSIS (PHASE 11.7)

**Protocol:** Phase 11.7 Pre-Registered Validation  
**Date:** 2026-09-21  
**Auditor:** Adversarial Experimental Reviewer  
**Status:** Certified Action-Level Alignment Analysis  

---

## 1. Overview & Verification Protocol

To determine whether agent success is driven by stable, deterministic behavioral policies or opportunistic stochastic artifacts, we performed exact step-by-step trajectory comparisons across deterministic seeds (41, 42, 43) for all 10 benchmark forms and 5 mechanism variants (150 total execution histories).

For each trial, the full sequential action trace:
$$\tau = \left[ (a_1.op, a_1.target, a_1.value), (a_2.op, a_2.target, a_2.value), \dots, (a_T.op, a_T.target, a_T.value) \right]$$
was logged to JSON and compared for strict equality:
$$\tau(s=41) \stackrel{?}{=} \tau(s=42) \stackrel{?}{=} \tau(s=43)$$

---

## 2. Trajectory Equality Across Seeds by Variant

| Mechanism Variant | Category | Forms with 100% Identical Traces across Seeds (41, 42, 43) | Trajectory Alignment Rate | Behavior Classification |
| :--- | :--- | :---: | :---: | :--- |
| **V0_NoProbe** | Reactive Baseline | 10 / 10 | 100.0% | Strictly Deterministic |
| **V1_RandomSafeProbe**| Stochastic Explorer | 0 / 10 | 0.0% | Truly Stochastic |
| **V2_SemanticProbe** | Prior Only | 10 / 10 | 100.0% | Strictly Deterministic |
| **V3_EmpiricalEffectProbe**| Uniform Prober | 10 / 10 | 100.0% | Strictly Deterministic |
| **V4_FullASD** | Closed-Loop Agent | 10 / 10 | 100.0% | Strictly Deterministic |

### Key Observations
* **[VERIFIED]:** In $V_4\text{ (FullASD)}$, across all 10 forms, the executed action sequence is 100% identical between Seed 41, Seed 42, and Seed 43.
* **[VERIFIED]:** In $V_1\text{ (RandomSafeProbe)}$, zero forms exhibited identical trajectories across seeds, verifying that random seeds properly randomize action selection.
* **[INTERPRETATION]:** The high success rate of FullASD (80.0%) is not driven by favorable random rolls or stochastic drift. It is governed by a fully deterministic, reproducible active-discovery policy.

---

## 3. FullASD ($V_4$) Trajectory Traces Across All 10 Forms

The following table summarizes the identical step sequences executed by $V_4$ across all 3 seeds:

| Form ID | Total Steps | Probing Actions | Discovery Path & Key Executed Actions | Form Outcome |
| :--- | :---: | :---: | :--- | :---: |
| **D1_01** | 10 | 5 | Safe probes on `citizenship_status`, `state_province`, `service_branch`, `veteran_id`; restores; replans; fills `veteran_id`; submits. | **SUCCESS (100%)** |
| **D2_01** | 9 | 4 | Probes `tax_entity_type` with candidate values; detects `tin_ein` requirement; fills entity and tax ID; submits. | **SUCCESS (100%)** |
| **D3_01** | 9 | 8 | Probes `cargo_class` ("Hazardous Materials"); restores; `chemical_category` hidden again; cannot reach `hazmat_license`; halts. | **FAILURE (0%)** |
| **D4_01** | 8 | 3 | Probes `requested_amount` with threshold values; detects `collateral_asset`; fills profile; submits. | **SUCCESS (100%)** |
| **D5_01** | 8 | 3 | Probes `country` ("United States"); reveals state dropdown options; selects state; fills profile; submits. | **SUCCESS (100%)** |
| **D6_01** | 9 | 4 | Probes `security_protocol`; reveals and confirms token validation; fills profile; submits. | **SUCCESS (100%)** |
| **D7_01** | 9 | 4 | Probes negative gating condition; verifies anti-requirement clearance; fills profile; submits. | **SUCCESS (100%)** |
| **D8_01** | 9 | 4 | Probes disjunctive options; identifies valid unlock branch; fills profile; submits. | **SUCCESS (100%)** |
| **D9_01** | 10 | 8 | Probes `clearance_tier` alone (no effect); probes `jurisdiction` alone (no effect); halts without token. | **FAILURE (0%)** |
| **D10_01** | 9 | 4 | Probes temporal state control; observes locking condition; plans safe sequence; fills profile; submits. | **SUCCESS (100%)** |

---

## 4. Analysis of Stochastic Exploration in $V_1$ (RandomSafeProbe)

In $V_1$, the agent chooses random valid actions up to the probe budget, restores state, and then attempts reactive completion:
* **Trajectory Divergence:** On Form `D1_01`, Seed 41 explored `[state_province, citizenship_status, service_branch]`, Seed 42 explored `[service_branch, state_province, citizenship_status]`, and Seed 43 explored `[citizenship_status, state_province, service_branch]` in differing order and with random parameter samplings.
* **Why $V_1$ Achieves 0.0% TSR Despite Exploration:**
  1. $V_1$ lacks a behavioral graph data structure. Observations made during exploration are not retained as formal causal dependency edges.
  2. Because all actions are restored to baseline before task execution begins, random probing leaves the DOM in its initial state.
  3. The downstream reactive planner in $V_1$ has no graph to consult and therefore attempts immediate profile submission, failing identically to $V_0$.
* **[VERIFIED]:** Active exploration without graph construction and dependency-aware replanning produces zero task completion utility.

---

## 5. Summary & Epistemic Synthesis

1. **[VERIFIED]:** FullASD demonstrates zero trajectory variance across deterministic seeds. Every trial on a given form executes the exact same probe sequence, infers the exact same graph edges, and executes the exact same plan.
2. **[VERIFIED]:** The failure of $V_4$ on `D3_01` and `D9_01` is strictly deterministic (3/3 failures on both forms). The agent does not fail due to intermittent timeouts or race conditions, but due to structural boundary limits.
3. **[INTERPRETATION]:** The empirical results are free from stochastic sampling artifacts, providing high confidence in the internal validity of the experimental findings.

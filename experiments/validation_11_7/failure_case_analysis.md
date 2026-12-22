# FAILURE CASE ANALYSIS: D3_01 AND D9_01 BOUNDARY LIMITS

**Protocol:** Phase 11.7 Pre-Registered Validation  
**Date:** 2026-09-21  
**Auditor:** Adversarial Experimental Reviewer  
**Status:** Certified Boundary Limit Analysis (Frozen Benchmark Invariant)

---

## 1. Executive Summary

In Phase 11.7, FullASD achieves 80.0% Task Success Rate (TSR) across the 10-form benchmark suite. It consistently fails on exactly two forms across all deterministic seeds:
1. `D3_01`: Multi-Hop Chained Dependency (International Cargo Customs Clearance)
2. `D9_01`: Dual-Condition Conjunctive Dependency (Special Access Program Verification)

Under the non-negotiable benchmark freeze rule, neither the benchmark HTML nor the agent code may be altered to artificially eliminate these failures. This document provides a rigorous, mechanistic diagnosis of why single-action atomic probing with baseline restoration is theoretically incapable of solving these two dependency structures.

---

## 2. Failure Diagnosis: Form D3_01 (Multi-Hop Chained Dependency)

### Form Architecture & Latent Graph
`D3_01` represents a sequential cascading dependency:
* Initial visible fields: `shipper_name`, `cargo_class`, `submit_btn`.
* Required task target: `hazmat_license` (present in user profile: `"HAZ-8834"`).
* Latent chain:
  $$\text{cargo\_class} = \text{"Hazardous Materials"} \xrightarrow{\text{REVEALS}} \text{chemical\_category}$$
  $$\text{chemical\_category} = \text{"Class 3 Flammable"} \xrightarrow{\text{REVEALS, REQUIRES}} \text{hazmat\_license}$$

### Mechanistic Execution Trace
1. **Hypothesis Generation:**
   `SemanticHypothesisGenerator` identifies that `hazmat_license` in `user_profile` is missing from the initial DOM. It hypothesizes that visible control `cargo_class` may reveal missing fields.
2. **Probing Hop 1:**
   `ProbeSelector` selects safe probe `(cargo_class, "Hazardous Materials")`.
   Browser executes action. State delta confirms that `chemical_category` becomes visible.
   Edge recorded: `cargo_class -> chemical_category [REVEALS]`.
3. **State Restoration Protocol:**
   Per the invariant active probing safety protocol (`execute_and_restore`), the probe executor restores `cargo_class` to its pre-probe baseline value (`""`).
   DOM reaction: As `cargo_class` returns to empty, the client-side JavaScript immediately hides `chemical_category`.
4. **State Baseline After Restoration:**
   The DOM returns to initial state. `chemical_category` is now absent from the DOM (`visibility: hidden` or removed).
5. **Replanning & Execution Failure:**
   The graph now contains `cargo_class -> chemical_category`. However, `hazmat_license` has not been discovered.
   `DynamicReplanner` attempts to fill profile fields. Because `hazmat_license` remains invisible in the DOM, the agent cannot select `hazmat_license`.
   Furthermore, because `chemical_category` is hidden in the restored DOM, `ProbeSelector` cannot probe `chemical_category`.
   The agent exhausts available visible probes and halts or reaches step limit without reaching the second hop.

### Epistemic Classification
* **[VERIFIED]:** Single-action atomic probing restores the DOM to initial baseline after every exploratory action.
* **[VERIFIED]:** The prerequisite for hop 2 (`chemical_category`) only exists in the DOM when hop 1 (`cargo_class`) remains persistently in the active non-baseline state.
* **[INTERPRETATION]:** Single-step atomic probing with immediate baseline restoration is mathematically memoryless with respect to multi-step state paths. Discovering a $K$-hop dependency ($K \ge 2$) requires either tree-search exploration with persistent branch states or forward path rollouts without immediate leaf restoration.

---

## 3. Failure Diagnosis: Form D9_01 (Dual-Condition Conjunctive Dependency)

### Form Architecture & Latent Graph
`D9_01` represents a boolean conjunctive ($A \land B$) dependency:
* Initial visible fields: `officer_name`, `badge_number`, `clearance_tier`, `jurisdiction`, `submit_btn`.
* Required task target: `security_token` (present in user profile: `"KEY-ALPHA-7"`).
* Latent conjunctive rule:
  $$\text{security\_token becomes visible} \iff (\text{clearance\_tier} = \text{"Top Secret"}) \land (\text{jurisdiction} = \text{"Federal Judiciary"})$$

### Mechanistic Execution Trace
1. **Hypothesis Generation:**
   The agent identifies `security_token` as an unfulfilled profile goal. It identifies `clearance_tier` and `jurisdiction` as potential candidate controls.
2. **Atomic Probing of Variable A:**
   `ProbeSelector` selects probe `(clearance_tier, "Top Secret")`.
   Baseline state of `jurisdiction` is `""` (unselected).
   Browser executes action. Client-side evaluation checks:
   ```javascript
   if (clearanceVal === 'Top Secret' && jurisdictionVal === 'Federal Judiciary') {
       tokenGroup.classList.remove('hidden');
   }
   ```
   Because `jurisdiction` is empty, the condition evaluates to `false`.
   State delta observes zero DOM mutations.
   Inference engine records: `NO_EFFECT`.
   Restoration restores `clearance_tier` to `""`.
3. **Atomic Probing of Variable B:**
   `ProbeSelector` selects probe `(jurisdiction, "Federal Judiciary")`.
   Baseline state of `clearance_tier` is `""` (unselected).
   Client-side evaluation checks condition: `false` (since `clearance_tier` is empty).
   State delta observes zero DOM mutations.
   Inference engine records: `NO_EFFECT`.
   Restoration restores `jurisdiction` to `""`.
4. **Conclusion of Discovery:**
   All individual candidate probes yield `NO_EFFECT`. The behavioral graph contains zero edges leading to `security_token`.
   `DynamicReplanner` cannot construct an unlock sequence for `security_token`.
   The agent halts without submitting or submits an incomplete form, triggering validation failure.

### Epistemic Classification
* **[VERIFIED]:** Probing evaluates one candidate action at a time while holding all other form fields at their baseline state (one-factor-at-a-time, OFAT).
* **[VERIFIED]:** In an $n$-variable conjunctive dependency ($n \ge 2$), every OFAT slice through the state space yields identical zero-mutation observations when the remaining $n-1$ variables are held at baseline.
* **[INTERPRETATION]:** OFAT atomic probing is theoretically blind to interaction effects of order $\ge 2$. Detecting conjunctive dependencies requires higher-order combinatorial probing (factorial design or joint perturbation pairs), which scales with complexity $O(M^k)$ where $M$ is domain size and $k$ is interaction degree.

---

## 4. Theoretical Capability Boundary of ASD-Agent

The failure of $V_4$ on `D3_01` and `D9_01` is not an implementation bug; it precisely maps the mathematical boundary of **Order-1 Atomic Probing with Baseline Restoration**:

| Dependency Class | Mechanism | Solvable by Order-1 Atomic Probing? | Architectural Requirement for Extension |
| :--- | :--- | :--- | :--- |
| **D1: Single Prerequisite** | $A \to B$ | **YES** (100% reproducible) | Order-1 atomic probing |
| **D2: Mutual Exclusion** | $A \implies \neg B$ | **YES** (100% reproducible) | Order-1 atomic probing |
| **D3: Multi-Hop Chained** | $A \to B \to C$ | **NO** (0% reproducible) | Persistent branch rollouts / tree search |
| **D4: Numeric Threshold** | $x \ge \theta \to B$ | **YES** (100% reproducible) | Order-1 boundary probing |
| **D5: Dynamic Select Cascade**| $A \to \text{options}(B)$ | **YES** (100% reproducible) | Order-1 atomic probing |
| **D6: Validation Gating** | $A = v \to \text{enable}(S)$ | **YES** (100% reproducible) | Order-1 atomic probing |
| **D7: Negation / Anti-Req** | $A \neq v \to \text{hide}(B)$ | **YES** (100% reproducible) | Order-1 atomic probing |
| **D8: Disjunctive Multi-Option**| $(A_1 \lor A_2) \to B$ | **YES** (100% reproducible) | Order-1 atomic probing (any branch succeeds) |
| **D9: Conjunctive Multi-Control**| $(A \land B) \to C$ | **NO** (0% reproducible) | Order-2 joint factorial probing |
| **D10: Temporal State Lock** | $A \to \text{lock}(B)$ | **YES** (100% reproducible) | Order-1 atomic probing |

---

## 5. Architectural Recommendations for Future Phases (Phase 12+)

Under the pre-registered protocol, these capabilities are explicitly out-of-scope for Phase 11.7. For subsequent research phases, the following principled extensions are indicated:
1. **Combinatorial Probe Pairs (Order-2 Probing):**
   When unfulfilled goals remain after Order-1 probing, generate joint candidate pairs $(a_1, a_2)$ targeting orthogonal select fields before restoring both.
2. **Non-Restorative Exploration Branches:**
   Allow probe sequences along promising causal chains: if action $a_1$ reveals new interactive control $c_2$, immediately evaluate candidate probes on $c_2$ prior to rolling back $a_1$.

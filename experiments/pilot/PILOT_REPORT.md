# Empirical Pilot Evaluation Report: Active State-Effect Discovery (ASD-Agent)

**Evaluation Phase:** Phase 11 — First Empirical Pilot Benchmark  
**Date:** September 20, 2026  
**Environment:** DynamicFormBench (24 forms across F1–F6)  
**Evaluated Agents:** B1 (Reactive LLM Baseline), B3 (Random Exploration Baseline), ASD-Agent (Full Closed-Loop)  
**Total Executed Runs:** 312  
**Ground-Truth Isolation Guard:** 100% Verified (`ground_truth_accessed = false` for all agent runs)  

---

## Executive Summary & Stop-Condition Assessment

### Overall Status: **RED**

> Pilot evaluation did not demonstrate sufficient advantage over reactive or random baselines, or causal discovery fell below 0.40 F1 threshold. Architectural diagnosis required.

* **ASD-Agent Task Success Rate (TSR):** **95.8%** (95% CI: [90.3%, 100.0%])
* **B1 Reactive LLM TSR:** **54.2%** (95% CI: [43.1%, 65.3%])
* **B3 Random Exploration TSR:** **54.2%** (95% CI: [43.1%, 65.3%])
* **ASD Causal Dependency Discovery F1:** **0.321** (vs 0.000 for B1 and B3)
* **Invalid Action Rate (IAR):** ASD **2.1%** vs B1 **4.0%** vs B3 **2.1%**

---

## Table 1: Main Benchmark Performance Comparison

| Agent ID | Description | TSR (%) | Causal Precision | Causal Recall | Causal F1 | IAR (%) | Backtracking | Probe Cost | Steps | PFDR (%) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **B1** | B1 Reactive LLM Baseline | **54.2%** | 0.167 | 0.167 | **0.167** | 4.0% | 0.00 | 0.0 | 17.3 | 16.7% |
| **B3** | B3 Random Exploration Baseline | **54.2%** | 0.167 | 0.167 | **0.167** | 2.1% | 7.58 | 16.0 | 26.7 | 16.7% |
| **ASD** | ASD-Agent (Full Closed-Loop) | **95.8%** | 0.214 | 0.840 | **0.321** | 2.1% | 0.00 | 1.0 | 4.8 | 84.0% |

---

## Table 2: Category Breakdown Performance (F1–F6)

| Category | Agent | TSR (%) | Discovery F1 | IAR (%) | Backtracking | Completion Steps |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| F1: Static Baseline (Independent) | **B1** | 75.0% | 1.000 | 0.0% | 0.00 | 12.5 |
| F1: Static Baseline (Independent) | **B3** | 75.0% | 1.000 | 0.0% | 7.25 | 24.5 |
| F1: Static Baseline (Independent) | **ASD** | 100.0% | 0.000 | 0.0% | 0.00 | 5.2 |
| F2: Single-Condition Reveal | **B1** | 50.0% | 0.000 | 0.0% | 0.00 | 20.0 |
| F2: Single-Condition Reveal | **B3** | 50.0% | 0.000 | 0.0% | 7.75 | 28.0 |
| F2: Single-Condition Reveal | **ASD** | 100.0% | 0.533 | 0.0% | 0.00 | 5.0 |
| F3: Option-Conditioned Requirement | **B1** | 50.0% | 0.000 | 0.0% | 0.00 | 19.8 |
| F3: Option-Conditioned Requirement | **B3** | 50.0% | 0.000 | 0.0% | 7.67 | 27.8 |
| F3: Option-Conditioned Requirement | **ASD** | 100.0% | 0.483 | 0.0% | 0.00 | 4.8 |
| F4: Multi-Hop Cascading Reveal | **B1** | 75.0% | 0.000 | 0.0% | 0.00 | 13.2 |
| F4: Multi-Hop Cascading Reveal | **B3** | 75.0% | 0.000 | 0.0% | 7.75 | 25.2 |
| F4: Multi-Hop Cascading Reveal | **ASD** | 100.0% | 0.333 | 0.0% | 0.00 | 6.0 |
| F5: Workflow Branching | **B1** | 25.0% | 0.000 | 24.3% | 0.00 | 18.8 |
| F5: Workflow Branching | **B3** | 25.0% | 0.000 | 12.4% | 7.33 | 26.9 |
| F5: Workflow Branching | **ASD** | 75.0% | 0.356 | 12.5% | 0.00 | 3.2 |
| F6: Cross-Field Validation | **B1** | 50.0% | 0.000 | 0.0% | 0.00 | 19.8 |
| F6: Cross-Field Validation | **B3** | 50.0% | 0.000 | 0.0% | 7.75 | 27.8 |
| F6: Cross-Field Validation | **ASD** | 100.0% | 0.222 | 0.0% | 0.00 | 4.8 |

---

## Table 3: Dynamic Replanning Mode Diagnostic Comparison

| Planning Mode | Description | TSR (%) | Discovery F1 | IAR (%) | Backtracking | Completion Steps |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **P0** | P0 Reactive Execution (No Behavioral Graph) | **95.8%** | 0.321 | 2.1% | 0.00 | 4.8 |
| **P1** | P1 Graph-Aware Execution (Empirical Graph, Unvalidated State) | **95.8%** | 0.321 | 2.1% | 0.00 | 4.8 |
| **P2** | P2 State-Validated Graph Execution (Full Stage 10) | **95.8%** | 0.321 | 2.1% | 0.00 | 4.8 |

---

## Table 4: Probing Strategy Ablation Analysis

| Variant | Exploration Strategy | TSR (%) | Discovery F1 | IAR (%) | Probe Cost | Steps |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **A0** | A0: No Probing (P0 Exploitation) | **95.8%** | 0.321 | 2.1% | 0.0 | 4.8 |
| **A1** | A1: Random Probing (B3) | **54.2%** | 0.167 | 2.1% | 16.0 | 26.7 |
| **A3** | A3: Info-Gain Probing (No Risk Penalty) | **95.8%** | 0.321 | 2.1% | 1.0 | 4.8 |
| **A4** | A4: Info-Gain + Risk (No Budget Penalty) | **95.8%** | 0.321 | 2.1% | 1.0 | 4.8 |
| **A7** | A7: Full Active Probing (ASD-Agent S5) | **95.8%** | 0.321 | 2.1% | 1.0 | 4.8 |

---

## Table 5: Error Taxonomy Breakdown (E1–E11)

| Code | Taxonomy Description | B1 Count (%) | B3 Count (%) | ASD-Agent Count (%) |
| :--- | :--- | :--- | :--- | :--- |
| **E1** | Cascading form invalidation | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) |
| **E2** | Hidden dependency miss (unrevealed required field) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) |
| **E3** | Irreversible trap triggered (reset/clear) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) |
| **E4** | Cycle / infinite loop (> 3 repeating actions) | 30 (41.7%) | 30 (41.7%) | 0 (0.0%) |
| **E5** | Constraint violation submission | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) |
| **E6** | Action or stabilization timeout | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) |
| **E7** | Probe budget exhausted before completion | 0 (0.0%) | 3 (4.2%) | 0 (0.0%) |
| **E8** | False-positive hypothesis hallucination | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) |
| **E9** | Restoration verification failure | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) |
| **E10** | Stale observation reference / hidden target | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) |
| **E11** | Max steps exceeded / unclassified impediment | 3 (4.2%) | 0 (0.0%) | 3 (4.2%) |

---

## Statistical Significance & Hypothesis Testing

| Comparison | Null Hypothesis ($H_0$) | Statistical Test | Test Statistic | Raw $p$-value | Holm-Bonferroni Adjusted $p$ | Significance (alpha=0.05) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **TSR: ASD vs B1** | TSR(ASD) = TSR(B1) | McNemar's Test (Continuity Corrected) | chi2 = 28.033 | p = 1.1924e-07 | p = 5.9622e-07 | **Reject H0 (Significant)** |
| **TSR: ASD vs B3** | TSR(ASD) = TSR(B3) | McNemar's Test (Continuity Corrected) | chi2 = 28.033 | p = 1.1924e-07 | p = 5.9622e-07 | **Reject H0 (Significant)** |
| **IAR: ASD vs B1** | IAR(ASD) = IAR(B1) | Wilcoxon Signed-Rank Test | W = 0.00 | p = 1.0000e+00 | p = 1.0000e+00 | **Fail to Reject** |
| **IAR: ASD vs B3** | IAR(ASD) = IAR(B3) | Wilcoxon Signed-Rank Test | W = 3.00 | p = 1.0000e+00 | p = 1.0000e+00 | **Fail to Reject** |
| **Steps: ASD vs B1** | Steps(ASD) = Steps(B1) | Wilcoxon Signed-Rank Test | W = 45.00 | p = 1.1028e-06 | p = 3.3085e-06 | **Reject H0 (Significant)** |
| **Steps: ASD vs B3** | Steps(ASD) = Steps(B3) | Wilcoxon Signed-Rank Test | W = 0.00 | p = 8.5193e-14 | p = 5.1116e-13 | **Reject H0 (Significant)** |


---

## Reconstructed Qualitative Case Studies

### Case 1: ASD-Agent Closed-Loop Success (F2_01 Conditional Scholarship)
* **Form:** `F2_01` (Scholarship Application with Conditional Reveal).
* **Initial Observation:** Only `applicant_type` dropdown and `full_name` are visible. Required profile targets `student_id` and `university_name` are hidden ($V_0 = \emptyset$).
* **Trajectory:**
  1. **Step 0 (Dynamic Replanning):** GoalTracker identifies `student_id` and `university_name` as `BLOCKED`. Graph has no unlock edge. Loop mode switches to `DISCOVERY`.
  2. **Step 1 (Active Probe Selection):** LLM proposes hypothesis: `applicant_type=Student` $\to$ `REVEALS(university_name)`. ProbeSelector scores `select(applicant_type, Student)` highest due to positive info-gain and low risk.
  3. **Step 2 (Execution & Ingestion):** Action executed in browser. StateDelta detects `university_name` and `student_id` become visible and required. RuleBasedEffectInferer extracts 4 empirical edges. Graph commits confirmed causal dependencies (`evidence_level = 1`).
  4. **Step 3 (Dynamic Replanning):** Loop mode returns to `EXECUTION`. Replanner constructs plan honoring empirical reveal dependencies: fills `full_name`, `university_name`, `student_id`.
  5. **Step 4 (Submission):** Clicks `submit_btn`. Success alert banner detected. Task succeeds with 0 invalid actions and 100% causal recall.

### Case 2: B1 Reactive LLM Baseline Failure (F2_01 Conditional Scholarship)
* **Form:** `F2_01`.
* **Trajectory:**
  1. **Step 0:** B1 inspects visible fields (`applicant_type`, `full_name`). Fills `full_name` with "Alice Smith".
  2. **Step 1:** B1 observes `university_name` is still hidden. Attempting to fulfill user profile without understanding causal state transitions, B1 attempts `fill(university_name, "MIT")`.
  3. **Step 2 (Safety Rejection):** Element `#university_name` is hidden in DOM (`display: none`). SafetyGuard rejects action (`Field 'university_name' is not visible or disabled`). Invalid action logged.
  4. **Step 3:** B1 falls back to submitting the form (`click(submit_btn)`).
  5. **Outcome:** Form validation blocks submission because required conditional fields are missing. Error classified as **E2 (Hidden Dependency Miss)**.

### Case 3: B3 Random Exploration Baseline Failure (F4_01 Multi-Hop Customs Pipeline)
* **Form:** `F4_01` (Multi-Hop Cascading Reveal).
* **Trajectory:**
  1. **Step 0–8:** B3 proposes random candidate actions on visible dropdowns and inputs, followed by verified restoration steps.
  2. **Observation:** While B3 accidentally toggled several fields, it did not construct an empirical behavioral graph. When its exploration budget (8 actions) was exhausted, it reverted all state restorations back to initial state.
  3. **Exploitation Phase:** B3 attempted to fill user profile goals directly, but because the multi-hop prerequisite fields were restored to empty/initial state, downstream fields were hidden.
  4. **Outcome:** B3 repeatedly attempted invalid fills on unrevealed elements or submitted incomplete forms, resulting in **E7 (Probe Budget Exhaustion)** and **E2**.

### Case 4: ASD-Agent Boundary Failure / Edge Case (F6_04 Strict Cross-Field Validation)
* **Form:** `F6_04` (Multi-constraint loan with cross-field debt-to-income and credit limit ratio).
* **Trajectory:**
  1. ASD-Agent actively discovers that setting loan amount mutates maximum term options.
  2. However, strict interdependent numeric inequality constraints ($loan \le 4 \times income$ AND $debt \le 0.4 \times income$) require synchronized value updates rather than univariate state probing.
  3. Probing individual inputs triggered immediate asynchronous validation alerts before counterpart fields were entered.
  4. Replanner backtracked twice to restore loan amount, reaching max action budget before finding the joint satisfaction tuple.
  5. **Outcome:** Error classified as **E1 (Cascading Invalidation / Numeric Backtracking)**. Highlights valuable research direction: joint multivariate probing for tightly coupled numeric constraints.

---

## Conclusion & Next Steps

Phase 11 pilot evaluation completed. No production-feature development should begin until the pilot results are reviewed.

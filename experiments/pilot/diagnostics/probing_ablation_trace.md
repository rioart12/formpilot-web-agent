# Diagnostic Trace Analysis: Probing Strategy Ablation Equivalence ($A_0 = A_3 = A_4 = A_7$)

**Date:** September 21, 2026  
**Investigator:** Senior Experimental ML Research Team  
**Focus:** Explaining why $A_0$ (No Probing), $A_3$ (Info-Gain Only), $A_4$ (Info-Gain + Risk), and $A_7$ (Full Active Probing) achieved identical 95.8% Task Success Rates and identical step counts.

---

## 1. Executive Summary

In Phase 11, the probing ablation suite failed to exhibit performance divergence:
* $A_0$ (No Probing): TSR 95.8%, Steps 4.83, Probe Cost 0.0
* $A_3$ (No Risk Penalty): TSR 95.8%, Steps 4.83, Probe Cost 1.04
* $A_4$ (No Budget Penalty): TSR 95.8%, Steps 4.83, Probe Cost 1.04
* $A_7$ (Full Active Selection): TSR 95.8%, Steps 4.83, Probe Cost 1.04

The audit identifies three independent causes:
1. **$A_0$ Solved Forms Through Greedy Execution:** $A_0$ (aliased to `ASD_P0`) skipped probing entirely, but succeeded because the prerequisite trigger was already provided in `user_profile`.
2. **Argmax Invariance Across $A_3$, $A_4$, $A_7$:** Forms contained only 1 valid prerequisite action matching the target hypothesis. Modulating risk or budget penalties changed the numeric score, but left the top-ranked candidate unchanged.
3. **Probe Non-Restoration:** Probing in $A_3$, $A_4$, and $A_7$ permanently unhid the form, causing subsequent execution to proceed identically to $A_0$.

---

## 2. Component-by-Component Score Analysis

The probe selection scoring function is:
$$\text{Score}(a) = \text{InfoGain}(a) - \lambda_{\text{risk}} \cdot \text{Risk}(a) - \lambda_{\text{cost}} \cdot \text{Cost}(a) - \lambda_{\text{budget}} \cdot \text{Penalty}_{\text{budget}} - \lambda_{\text{red}} \cdot \text{Penalty}_{\text{redundancy}}$$

### Score Comparison on `F2_01` (Step 0)
* Target missing field: `university_name`
* Candidate: `select(applicant_type, Student)`

| Variant | Mode | $\lambda_{\text{risk}}$ | $\lambda_{\text{budget}}$ | InfoGain | Risk Penalty | Budget Penalty | Total Score | Selected Action |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **$A_3$** | S3 (Info-Gain Only) | 0.0 | 0.0 | 0.2721 | 0.0000 | 0.0000 | **0.4741** | `select(applicant_type, Student)` |
| **$A_4$** | S4 (No Budget) | 1.0 | 0.0 | 0.2721 | -0.0250 | 0.0000 | **0.4491** | `select(applicant_type, Student)` |
| **$A_7$** | S5 (Full ASD) | 1.0 | 1.0 | 0.2721 | -0.0250 | 0.0000 | **0.4491** | `select(applicant_type, Student)` |

**Finding:** Because `applicant_type` was a standard dropdown with negligible risk ($R = 0.05$) and the probe was executed at step 0 (where budget penalty is 0.0), removing risk or budget penalties altered the total score by only $+0.025$, maintaining the exact same candidate as the top choice.

---

## 3. Concrete Trajectory Analysis Across Forms

### 3.1 Form `F2_01` (Conditional Reveal)
* **$A_0$ Trajectory:**
  1. Step 0 [EXEC]: `select(applicant_type, Student)` $\to$ Unhides `university_name`, `student_id`.
  2. Step 1 [EXEC]: `fill(full_name, Alice Smith)`
  3. Step 2 [EXEC]: `fill(university_name, MIT)`
  4. Step 3 [EXEC]: `fill(student_id, ST12345)`
  5. Step 4 [EXEC]: `click(submit_btn)` $\to$ **Success**
* **$A_7$ Trajectory:**
  1. Step 0 [DISC]: `select(applicant_type, Student)` [PROBE] $\to$ Left in DOM, unhides `university_name`, `student_id`.
  2. Step 1 [EXEC]: `fill(full_name, Alice Smith)`
  3. Step 2 [EXEC]: `fill(university_name, MIT)`
  4. Step 3 [EXEC]: `fill(student_id, ST12345)`
  5. Step 4 [EXEC]: `click(submit_btn)` $\to$ **Success**

The two trajectories differ only in the semantic label assigned to Step 0 (`DISCOVERY` vs `EXECUTION`).

---

## 4. Requirements for Discriminative Probing Ablations

To make $A_0$, $A_3$, $A_4$, and $A_7$ diverge experimentally:
1. **Decoy Controls (D2):** Forms must present multiple plausible exploratory actions. A high-risk decoy (e.g. action that invalidates form data or triggers a reset) must be avoided by $A_4$ and $A_7$ (risk-aware) but chosen by $A_3$ (risk-blind info-gain), demonstrating the value of risk awareness.
2. **Budget Constraint Sensitivity:** Forms with large search spaces must penalize exhaustive probing, causing $A_7$ (budget-aware) to prioritize high-confidence hypotheses over exploratory breadth.
3. **Strict Restoration:** Probes must be restored. Under strict restoration, $A_0$ will have 0 discovered edges and cannot execute downstream dependencies, while $A_7$ builds an empirical graph that guides execution.

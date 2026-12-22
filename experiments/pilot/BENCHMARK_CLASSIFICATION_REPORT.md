# Benchmark Necessity Classification Report: DynamicFormBench (Phase 11 Suite)

**Date:** September 21, 2026  
**Auditor:** Senior Experimental ML Research Team  
**Evaluation Scope:** All 24 forms in DynamicFormBench (`F1_01` through `F6_04`)  
**Status:** Completed  

---

## 1. Classification Taxonomy

To determine whether benchmark tasks genuinely test the active discovery hypothesis, every form is evaluated against an operational necessity taxonomy:

* **M0 — Discovery Unnecessary:** All required task fields and interactive controls are visible and enabled in the initial observation. The task can be completed directly from initial visible state.
* **M1 — Discovery Helpful but Not Necessary:** Dynamic dependencies exist in the DOM, but all prerequisite actions and values are pre-specified in `user_profile`. An agent with no discovery policy can solve the form through standard greedy profile execution.
* **M2 — Discovery Operationally Necessary:** At least one required workflow transition cannot be reached through the baseline execution policy without discovering an un-specified latent state effect.
* **M3 — Multi-Step Discovery Necessary:** A sequence of distinct discoveries across multiple state transitions is strictly required to reach the final goal.

---

## 2. Census of Current 24 Benchmark Forms

| Form ID | Category | Hidden Dependencies | Prerequisite Sources | Sources In Profile? | Classification | Operational Finding |
| :--- | :--- | :---: | :--- | :---: | :---: | :--- |
| **F1_01** | F1: Static Baseline | 0 | None | N/A | **M0** | All 5 fields visible initially. No dependencies. |
| **F1_02** | F1: Static Baseline | 0 | None | N/A | **M0** | All 5 fields visible initially. No dependencies. |
| **F1_03** | F1: Static Baseline | 0 | None | N/A | **M0** | All 5 fields visible initially. No dependencies. |
| **F1_04** | F1: Static Baseline | 0 | None | N/A | **M0** | All 5 fields visible initially. No dependencies. |
| **F2_01** | F2: Conditional Reveal | 4 | `applicant_type` | Yes | **M1** | `applicant_type: "Student"` given in profile. Solved greedily. |
| **F2_02** | F2: Conditional Reveal | 4 | `vehicle_type` | Yes | **M1** | `vehicle_type: "Motorcycle"` given in profile. Solved greedily. |
| **F2_03** | F2: Conditional Reveal | 4 | `has_chronic_condition` | Yes | **M1** | `has_chronic_condition: true` given in profile. Solved greedily. |
| **F2_04** | F2: Conditional Reveal | 4 | `membership_tier` | Yes | **M1** | `membership_tier: "Executive"` given in profile. Solved greedily. |
| **F3_01** | F3: Option Requirement | 4 | `residency_status` | Yes | **M1** | `residency_status: "Expatriate"` given in profile. Solved greedily. |
| **F3_02** | F3: Option Requirement | 4 | `license_type` | Yes | **M1** | `license_type: "Commercial"` given in profile. Solved greedily. |
| **F3_03** | F3: Option Requirement | 3 | `contains_hazmat` | Yes | **M1** | `contains_hazmat: true` given in profile. Solved greedily. |
| **F3_04** | F3: Option Requirement | 4 | `account_structure` | Yes | **M1** | `account_structure: "Joint"` given in profile. Solved greedily. |
| **F4_01** | F4: Cascading Reveal | 3 | `declaration_type`, `export_region` | Yes | **M1** | Both hops pre-specified in profile. Solved greedily. |
| **F4_02** | F4: Cascading Reveal | 3 | `travel_purpose`, `sponsor_category` | Yes | **M1** | Both hops pre-specified in profile. Solved greedily. |
| **F4_03** | F4: Cascading Reveal | 3 | `claim_reason`, `defect_classification` | Yes | **M1** | Both hops pre-specified in profile. Solved greedily. |
| **F4_04** | F4: Cascading Reveal | 3 | `property_cat`, `zoning_class` | Yes | **M1** | Both hops pre-specified in profile. Solved greedily. |
| **F5_01** | F5: Workflow Branching | 3 | `payment_rail` | Yes | **M1** | Branch pre-specified in profile. Solved greedily. |
| **F5_02** | F5: Workflow Branching | 2 | `billing_period` | Yes | **M1** | Branch pre-specified in profile. Solved greedily. |
| **F5_03** | F5: Workflow Branching | 3 | `fleet_category` | Yes | **M1** | Branch pre-specified in profile. Solved greedily. |
| **F5_04** | F5: Workflow Branching | 3 | `ticket_tier` | Yes | **M1** | Branch pre-specified in profile. Solved greedily. |
| **F6_01** | F6: Cross-Validation | 2 | `loan_amount` | Yes | **M1** | Numeric value given in profile. Solved greedily. |
| **F6_02** | F6: Cross-Validation | 2 | `transfer_amount` | Yes | **M1** | Numeric value given in profile. Solved greedily. |
| **F6_03** | F6: Cross-Validation | 2 | `requested_limit` | Yes | **M1** | Numeric value given in profile. Solved greedily. |
| **F6_04** | F6: Cross-Validation | 2 | `confirm_passphrase` | Yes | **M1** | Passphrase given in profile. Solved greedily. |

---

## 3. Benchmark Metric: Discovery Necessity Rate (DNR)

We define the **Discovery Necessity Rate (DNR)** as the fraction of benchmark forms that strictly require discovery to reach the goal:
$$\text{DNR} = \frac{|M2| + |M3|}{N_{\text{total}}}$$

* **Phase 11 Benchmark Census:**
  * $|M0| = 4$ ($16.7\%$)
  * $|M1| = 20$ ($83.3\%$)
  * $|M2| = 0$ ($0.0\%$)
  * $|M3| = 0$ ($0.0\%$)
  * **Overall DNR = 0.0%** (95% CI: $[0.0\%, 0.0\%]$)

---

## 4. Conclusion & Implications

The measured $\text{DNR} = 0.0\%$ conclusively explains the Phase 11 experimental outcomes:
1. **$P_0 = P_1 = P_2$:** Because no form required active discovery, the presence of the graph and state-validation engine provided zero operational advantage over reactive execution ($P_0$).
2. **$A_0 = A_3 = A_4 = A_7$:** Disabling probing ($A_0$) had zero effect on task success because probing was unnecessary to complete the tasks.
3. **Requirement for Phase 11.5 Repair:** The repaired benchmark must achieve $\text{DNR} \ge 80\%$, ensuring that tasks cannot be solved without actively discovering latent prerequisites that are NOT handed to the agent in the user profile.

# Phase 11.5 Audit: Information Leakage & Benchmark Contamination

**Date:** September 21, 2026  
**Auditor:** Senior Experimental ML Research Team  
**Scope:** `dynamic_form_bench/`, `asd_agent/`, `experiments/pilot/`  
**Status:** Completed  

---

## 1. Information Leakage Assessment Summary

A systematic review was conducted to determine whether benchmark structure, metadata, identifiers, or prompt configurations leaked expected dependencies or gave unintended advantages to specific agents.

| Potential Leak Vector | Present? | Severity | Description |
| :--- | :--- | :--- | :--- |
| **Prerequisite Value in User Profile** | **YES** | **CRITICAL** | Every upstream trigger field and its unlocking value were explicitly supplied in `user_profile`. |
| **Form/File Naming in Prompts** | NO | LOW | File names (`f2_...html`) contain category markers, but are NOT injected into agent prompts. |
| **Field ID Semantic Alignment** | YES | ACCEPTABLE | Natural semantic associations exist (e.g. `applicant_type` -> `student_id`), consistent with real web forms. |
| **Label Text Instruction Leak** | NO | NONE | Form labels do not explicitly instruct the user on hidden dependencies (e.g. no "Select Student to see Student ID"). |
| **Ground-Truth Metadata File Leak** | NO | VERIFIED | `ground_truth_accessed: false` verified across all runs; no agent directly read `ground_truth/*.json`. |
| **Mock LLM Baseline Asymmetry** | **YES** | **HIGH** | `ReactiveBaselineLLMProvider` was hardcoded to blindly attempt filling missing fields once visible fields were exhausted. |
| **DOM Ordering Bias** | YES | MODERATE | Form DOM order placed upstream trigger fields before downstream hidden sections, aiding top-to-bottom greedy execution. |

---

## 2. Detailed Findings

### 2.1 Critical Leak: Prerequisite Value Exposure in User Profiles
In standard web-form interaction, a user has a high-level goal (e.g. "Register for university scholarship with Student ID"). In the Phase 11 benchmark, the user profile was modeled as a flat dictionary containing both the goal data and the upstream trigger values:
```json
{
  "applicant_type": "Student",
  "full_name": "Alice Smith",
  "university_name": "MIT",
  "student_id": "ST12345"
}
```
Here, `applicant_type: "Student"` is the exact prerequisite intervention needed to reveal `university_name` and `student_id`.
Because this key-value pair is supplied directly in the profile:
1. An agent requires zero causal reasoning or discovery: it simply matches the visible `#applicant_type` dropdown to its profile key and sets the value to `"Student"`.
2. The form immediately reveals the hidden fields.
3. This completely neutralizes the need for active discovery, turning all M2/M3 forms into M0/M1 tasks.

### 2.2 Baseline Policy Asymmetry: Hardcoded Blind Fills in `ReactiveBaselineLLMProvider`
In `asd_agent/probing/llm_provider.py` (lines 115–124):
```python
# 4. Check for profile fields that are missing from visible fields
for pf_key, pf_val in profile.items():
    if pf_key not in vis_fields:
        # Blind attempt to fill missing field (triggers safety rejection / E2)
        return json.dumps({
            "action_op": "fill",
            "target_field_id": pf_key,
            "value": str(pf_val),
            "rationale": f"Attempting to fill profile field '{pf_key}'."
        })
```
When B1 exhausts visible profile fields, this mock LLM implementation forces it to propose an invalid action on an unrevealed field, guaranteeing an invalid action rejection (`SafetyGuard` rejection). This artificially penalized B1's invalid action rate (IAR) and triggered infinite loops (E4), rather than testing whether a general LLM would attempt alternative interactions.

### 2.3 Identifier and Label Analysis
* **Field IDs:** Identifiers such as `applicant_type`, `student_id`, `vehicle_type`, `helmet_brand` mirror standard production web forms. While they provide semantic priors for LLMs, this reflects real-world web architecture rather than synthetic contamination.
* **HTML Content:** JavaScript event handlers (`addEventListener('change', ...)`) dynamically toggle section visibility (`display: block / none`). No hidden comment tags or DOM attributes leak dependencies to state extraction.

---

## 3. Mandatory Benchmark Invariants for Repaired Suite

To eliminate contamination in the repaired Phase 11.5 benchmark:
1. **Separation of User Goal from Prerequisite Trigger:**
   * `user_profile` must contain ONLY the actual goal targets (e.g. `university_name`, `student_id`).
   * The prerequisite control (e.g. `applicant_type` or authorization toggle) must NOT be pre-specified in the user profile.
   * The agent must deduce through semantic hypothesis generation and empirical state-effect probing which upstream action reveals its target fields.
2. **Standardized Completion Checking:**
   * Baselines and ASD must share an identical, robust `is_task_complete` protocol that evaluates both DOM states and alerts.
3. **Decoy Controls (D2):**
   * Forms must provide plausible alternative options and decoy controls that do not reveal the target, penalizing blind trial-and-error.

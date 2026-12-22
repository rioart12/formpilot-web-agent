# Phase 11.5 Audit: Experimental Pipeline, Execution Integrity & Defect Diagnosis

**Date:** September 21, 2026  
**Auditor:** Senior Experimental ML & Software Testing Research Team  
**Scope:** `experiments/pilot/`, `asd_agent/`, `dynamic_form_bench/`  
**Status:** Completed  

---

## 1. Executive Summary

A hostile audit of the Phase 11 pilot evaluation reveals that the headline findings—specifically the 95.8% vs 54.2% Task Success Rate (TSR) margin of ASD-Agent over baseline agents (B1 and B3)—were predominantly produced by an **implementation asymmetry in task completion detection** and a **benchmark design flaw where prerequisite actions were leaked in user profiles**. 

Furthermore, the diagnostic equality ($P_0 = P_1 = P_2$) and ablation equality ($A_0 = A_3 = A_4 = A_7$) were caused by **un-restored probe state side-effects** and **alias mappings in the analysis script** that reused runs rather than executing independent conditions.

These findings do not invalidate the ASD architecture; rather, they demonstrate that the Phase 11 pilot benchmark was saturated and incapable of testing active state-effect discovery.

---

## 2. Run Count & Matrix Reconciliation

### 2.1 The 312 vs 408 Trial Discrepancy
The expected matrix if all variants had been run independently across 3 seeds would have been:
$$\text{Primary: } 24 \times 3 \times 3 = 216$$
$$\text{Diagnostics } (P_0, P_1, P_2): 24 \times 3 \times 1 = 72$$
$$\text{Ablations } (A_0, A_1, A_3, A_4, A_7): 24 \times 5 \times 1 = 120$$
$$\text{Total Expected: } 408$$

The actual execution in `experiments/pilot/runner.py` logged **312 runs** to `pilot_results.csv`:
* **B1 (Reactive LLM):** 72 runs ($24 \text{ forms} \times 3 \text{ seeds}$)
* **B3 (Random Exploration):** 72 runs ($24 \text{ forms} \times 3 \text{ seeds}$)
* **ASD (Full ASD-Agent):** 72 runs ($24 \text{ forms} \times 3 \text{ seeds}$)
* **ASD_P0 (Reactive Mode, 0 Probes):** 24 runs ($24 \text{ forms} \times 1 \text{ seed: Seed 1}$)
* **ASD_P1 (Graph-Aware Mode, 8 Probes):** 24 runs ($24 \text{ forms} \times 1 \text{ seed: Seed 1}$)
* **A3 (No Risk Penalty):** 24 runs ($24 \text{ forms} \times 1 \text{ seed: Seed 1}$)
* **A4 (No Budget Penalty):** 24 runs ($24 \text{ forms} \times 1 \text{ seed: Seed 1}$)
* **Total Executed in CSV:** $72 + 72 + 72 + 24 + 24 + 24 + 24 = 312$ runs.

### 2.2 Table Aliasing in Analysis
In `experiments/pilot/analysis.py`:
* **Table 3 (Planning Modes):** `ASD_P2` was not executed as a separate condition. Line 211 mapped `ASD_P2` directly to the 72 primary `ASD` runs (`pid == "ASD_P2" and r["agent_id"] == "ASD"`).
* **Table 4 (Probing Ablations):**
  * `A0` was mapped to `ASD_P0` (Line 231).
  * `A1` was mapped to `B3` (Line 232).
  * `A7` was mapped to `ASD` (Line 235).
  * Only `A3` and `A4` were distinct runs.

**Audit Finding:** The reported tables reused runs across conditions. While logically motivated (since $A_7 \equiv \text{ASD}$ and $A_0 \equiv \text{ASD\_P0}$ in configuration), this was not explicitly declared as an alias in the report text, creating the appearance of 408 independently executed runs.

---

## 3. Root Cause Analysis: Implementation Defects

### Defect 1: Asymmetric Task Completion Check
* **File Locations:**
  * `asd_agent/agents/reactive_agent.py:146-151`
  * `asd_agent/agents/random_explorer.py:143-147`
  * `asd_agent/agents/asd_agent.py:396-412`
* **Mechanism:**
  In `reactive_agent.py` and `random_explorer.py`:
  ```python
  def is_task_complete(self, observation: FormObservation) -> bool:
      for alert in observation.active_alerts:
          if "submitted successfully" in alert.lower() or "registered" in alert.lower():
              return True
      return False
  ```
  In `asd_agent.py`:
  ```python
  def is_task_complete(self, observation: FormObservation) -> bool:
      for alert in observation.active_alerts:
          if any(w in alert.lower() for w in ["success", "submitted", "registered", "approved", "complete", "saved"]):
              return True
      status_field = observation.fields.get("submission_status")
      if status_field and status_field.visible and any(w in (status_field.value or "").lower() for w in ["success", "submitted", ...]):
          return True
      for f in observation.fields.values():
          if f.visible and any(w in (f.value or "").lower() or w in (f.label or "").lower() for w in ["success", ...]):
              return True
      return False
  ```
* **Impact:** 11 out of 24 benchmark forms (`F1_03`, `F2_02`, `F2_04`, `F3_02`, `F3_04`, `F4_03`, `F5_02`, `F5_03`, `F6_02`, `F6_04`) render submission confirmation via DOM text (e.g. `<div id="submission_status">Quote calculated successfully!</div>`) rather than `window.alert`.
  On all 11 forms, B1 and B3 filled every field correctly and clicked `submit_btn` on step 4. However, because their completion check did not inspect DOM status elements, they remained in the execution loop, clicking `submit_btn` repeatedly until reaching the step limit (35 steps), and were marked as **FAILED**.
  Subtracting these 11 artificial failures ($11/24 = 45.83\%$) converts B1's TSR from $54.2\%$ to $95.8\%$, exactly equal to ASD-Agent.

### Defect 2: Probe State Non-Restoration
* **File Location:** `asd_agent/agents/asd_agent.py:230-284` (`_run_discovery_step`)
* **Mechanism:**
  When `ASDAgent` executes an active probe, it performs:
  ```python
  obs_after, delta = await self.executor.execute_action(page, probe_action)
  ```
  It records the state delta and updates the behavioral graph, but **never executes a restoration action** to return the form control to its initial state.
* **Impact:** The probe action (e.g. `select(applicant_type, Student)`) permanently alters the browser DOM. The dynamic form's JavaScript triggers and exposes the hidden fields. When the agent enters `EXECUTION` mode in Step 1, all downstream target fields are already visible and interactable. Probing functioned as opportunistic execution rather than non-destructive interventional discovery.

### Defect 3: Prerequisite Leakage in User Profiles
* **File Location:** `dynamic_form_bench/ground_truth/*.json`
* **Mechanism:**
  In all 24 ground-truth definitions, every upstream prerequisite field and condition value is explicitly specified in `user_profile`. For example, in `F2_01`:
  ```json
  "user_profile": {
    "applicant_type": "Student",
    "full_name": "Alice Smith",
    "university_name": "MIT",
    "student_id": "ST12345"
  }
  ```
* **Impact:** An agent without probing capabilities (`ASD_P0` / $A_0$) simply iterates over visible fields that match keys in its `user_profile`. When it sets `applicant_type="Student"`, it does so simply to fulfill its profile goal, unintentionally unlocking the downstream fields. Discovery was never necessary.

---

## 4. Experimental Threats & Threats to Validity

1. **Construct Validity (Mechanism Confounding):** The experiment measured differences in completion checking rather than state-effect discovery. The behavioral graph was constructed in ASD runs, but was behaviorally inert during execution because all dependencies were already unlocked by the un-restored probe.
2. **Internal Validity (Ablation Non-Divergence):** Because each form presented only one visible candidate matching the target hypothesis, scoring variations (information gain alone vs risk-penalized vs budget-penalized) all selected the identical action.
3. **Statistical Validity (Unit of Analysis):** The 216 primary runs consisted of 24 forms evaluated 3 times each. Treating all 72 runs per agent as independent observations in McNemar's test violated the repeated-measures structure across forms.

---

## 5. Unresolved Questions for Phase 11.5

1. When `is_task_complete` is standardized and probe actions are strictly restored, will baseline agents fail on forms where prerequisite actions are truly latent?
2. If the user profile specifies the *end goal* (e.g. `university_name="MIT"`) but *omits* the prerequisite trigger (`applicant_type`), can a reactive agent succeed?
3. What is the empirical value of the learned behavioral graph when actions must be planned across multi-hop dependencies with decoy paths?

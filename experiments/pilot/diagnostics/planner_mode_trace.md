# Diagnostic Trace Analysis: Planning Mode Equivalence ($P_0 = P_1 = P_2$)

**Date:** September 21, 2026  
**Investigator:** Senior Experimental ML Research Team  
**Focus:** Explaining why $P_0$ (Reactive, No Graph), $P_1$ (Graph-Aware, No Validation), and $P_2$ (State-Validated Graph) produced identical Task Success Rates and identical action sequences.

---

## 1. Core Question & Direct Answer

> **Question:** Does the learned behavioral graph and state-validation machinery actually alter decisions, or is it currently observationally present but behaviorally irrelevant?

**Direct Answer:** In the Phase 11 pilot benchmark, **the behavioral graph and state validation machinery were observationally present but behaviorally irrelevant.** 

They altered no execution decisions because:
1. Prerequisite actions were already pre-populated in `user_profile`.
2. Probes executed in discovery mode were never restored to their initial baseline state.
3. Once a probe executed, the browser DOM retained the unlocked state, rendering all downstream fields immediately available to ordinary greedy execution.

---

## 2. Empirical Trace Comparisons on Representative Forms

### 2.1 Static Baseline Form (`F1_01`: Standard Job Application)
* **Form Structure:** All 5 fields (`full_name`, `email`, `years_experience`, `phone`, `portfolio_url`) are visible and independent from step 0.
* **Trace Comparison:**

| Step | $P_0$ Reactive Action | $P_1$ Graph-Aware Action | $P_2$ State-Validated Action | State Change |
| :---: | :--- | :--- | :--- | :---: |
| 0 | `fill(full_name, Alice Smith)` | `fill(full_name, Alice Smith)` | `fill(full_name, Alice Smith)` | Yes |
| 1 | `fill(email, alice@example.com)` | `fill(email, alice@example.com)` | `fill(email, alice@example.com)` | Yes |
| 2 | `select(years_experience, 2-4)` | `select(years_experience, 2-4)` | `select(years_experience, 2-4)` | Yes |
| 3 | `fill(phone, 555-0199)` | `fill(phone, 555-0199)` | `fill(phone, 555-0199)` | Yes |
| 4 | `fill(portfolio_url, https://...)` | `fill(portfolio_url, https://...)` | `fill(portfolio_url, https://...)` | Yes |
| 5 | `click(submit_btn)` | `click(submit_btn)` | `click(submit_btn)` | Form Submitted |

* **Analysis:** All goals are available at step 0. No agent ever enters `DISCOVERY` mode. Graph constraints are empty. $P_0$, $P_1$, and $P_2$ execute the identical greedy sequence.

---

### 2.2 Single Hidden Dependency Form (`F2_01`: Conditional Scholarship)
* **Form Structure:** Initial state shows only `applicant_type` and `full_name`. Target fields `university_name` and `student_id` are hidden until `applicant_type="Student"`.
* **Trace Comparison:**

| Step | Mode ($P_0$) | $P_0$ Action | Mode ($P_1$) | $P_1$ Action | Mode ($P_2$) | $P_2$ Action |
| :---: | :---: | :--- | :---: | :--- | :---: | :--- |
| 0 | EXEC | `select(applicant_type, Student)` | DISC | `select(applicant_type, Student)` [PROBE] | DISC | `select(applicant_type, Student)` [PROBE] |
| 1 | EXEC | `fill(full_name, Alice Smith)` | EXEC | `fill(full_name, Alice Smith)` | EXEC | `fill(full_name, Alice Smith)` |
| 2 | EXEC | `fill(university_name, MIT)` | EXEC | `fill(university_name, MIT)` | EXEC | `fill(university_name, MIT)` |
| 3 | EXEC | `fill(student_id, ST12345)` | EXEC | `fill(student_id, ST12345)` | EXEC | `fill(student_id, ST12345)` |
| 4 | EXEC | `click(submit_btn)` | EXEC | `click(submit_btn)` | EXEC | `click(submit_btn)` |

* **Mechanism Breakdown:**
  * **In $P_0$:** At step 0, `applicant_type` is available and has value `"Student"` in `user_profile`. $P_0$ picks it to satisfy its goal. Executing this action triggers the form's JavaScript and reveals `university_name` and `student_id`. At step 1, all remaining goals are visible and filled.
  * **In $P_1$ and $P_2$:** At step 0, `university_name` is blocked, so the agent triggers `DISCOVERY`. It probes `select(applicant_type, Student)`. **Crucially, the agent does not restore the dropdown to empty.** The form reveals the hidden fields. At step 1, the agent checks remaining goals: all are now visible! The loop switches to `EXECUTION`. 
  * Because all fields are visible, the graph's `PRECONDITION_REVEAL` edge is never needed to plan an unblocking step. $P_1$ and $P_2$ simply execute the exact same fills as $P_0$.

---

### 2.3 Multi-Hop Cascading Form (`F4_01`: Multi-Hop Customs Pipeline)
* **Form Structure:** `declaration_type="Commercial"` reveals `export_region`. Setting `export_region="Non-EU"` reveals `customs_broker_id` and `tariff_category`.
* **Trace Comparison:**

| Step | Mode ($P_0$) | $P_0$ Action | Mode ($P_1$) | $P_1$ Action | Mode ($P_2$) | $P_2$ Action |
| :---: | :---: | :--- | :---: | :--- | :---: | :--- |
| 0 | EXEC | `select(declaration_type, Commercial)` | DISC | `select(declaration_type, Commercial)` [PROBE] | DISC | `select(declaration_type, Commercial)` [PROBE] |
| 1 | EXEC | `select(export_region, Non-EU)` | DISC | `select(export_region, Non-EU)` [PROBE] | DISC | `select(export_region, Non-EU)` [PROBE] |
| 2 | EXEC | `fill(customs_broker_id, BROKER99)` | EXEC | `fill(customs_broker_id, BROKER99)` | EXEC | `fill(customs_broker_id, BROKER99)` |
| 3 | EXEC | `select(tariff_category, GENERAL)` | EXEC | `select(tariff_category, GENERAL)` | EXEC | `select(tariff_category, GENERAL)` |
| 4 | EXEC | `select(shipping_mode, STANDARD)` | EXEC | `select(shipping_mode, STANDARD)` | EXEC | `select(shipping_mode, STANDARD)` |
| 5 | EXEC | `click(submit_btn)` | EXEC | `click(submit_btn)` | EXEC | `click(submit_btn)` |

* **Analysis:**
  * Even in a multi-hop scenario, the exact prerequisite values (`Commercial`, `Non-EU`) were present in `user_profile`.
  * $P_0$ executed them greedily in DOM order (Hop 1 then Hop 2).
  * $P_1$ and $P_2$ probed them in the exact same order and left both active in the DOM.
  * Result: 100% identical final trajectories across all 3 modes.

---

## 3. Required Architectural Fix for Valid Planning Mode Isolation

To make $P_0$, $P_1$, and $P_2$ behaviorally distinct:
1. **Strict Probe Restoration:** Any probe executed in discovery mode MUST be followed by a verified restoration action returning the control to its pre-probe state.
2. **Latent Prerequisite:** The user profile must state the desired goal (e.g. `tariff_category="GENERAL"`) WITHOUT stating the prerequisite declarations (`Commercial`, `Non-EU`).
3. **Graph-Driven Execution:** Only an agent with a learned graph ($P_1, P_2$) will know that it must set `declaration_type="Commercial"` and `export_region="Non-EU"` during execution mode to unlock its goal. $P_0$ (having no graph and no profile key for declaration type) will fail or remain stuck.

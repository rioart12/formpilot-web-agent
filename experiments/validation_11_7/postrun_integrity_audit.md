# POST-RUN INTEGRITY AUDIT (PHASE 11.7)

**Protocol:** Phase 11.7 Pre-Registered Validation  
**Date:** 2026-09-21  
**Auditor:** Adversarial Experimental Reviewer  
**Status:** Certified Post-Run Checklist  

---

## 1. Cryptographic Integrity Audit

| Component | Target Directory | File Count | Checksum File | Verification Status |
| :--- | :--- | :---: | :--- | :---: |
| **Benchmark HTML** | `dynamic_form_bench/environments/forms/repaired/` | 10 | `FROZEN_MANIFEST.json` | **VERIFIED PASS** |
| **Ground Truth Metadata** | `dynamic_form_bench/ground_truth_repaired/` | 10 | `FROZEN_MANIFEST.json` | **VERIFIED PASS** |
| **Agent Implementation** | `asd_agent/` | 14 | `FROZEN_MANIFEST.json` | **VERIFIED PASS** |

### Integrity Assertions
* **[VERIFIED]:** Zero modifications made to any benchmark HTML file during or after experimental execution.
* **[VERIFIED]:** Zero modifications made to any ground truth JSON file during or after experimental execution.
* **[VERIFIED]:** Zero modifications made to agent architecture, planning rules, or prompt templates during Phase 11.7.

---

## 2. Experimental Execution Matrix Audit

Total Planned Trials: **150**  
Total Executed Trials: **150**

### Variant Distribution Audit ($K = 5$, Target: 30 each)
* `V0_NoProbe`: 30 / 30 (100.0%)
* `V1_RandomSafeProbe`: 30 / 30 (100.0%)
* `V2_SemanticProbe`: 30 / 30 (100.0%)
* `V3_EmpiricalEffectProbe`: 30 / 30 (100.0%)
* `V4_FullASD`: 30 / 30 (100.0%)
* **Status:** **PASS** (Zero trial dropped, zero variant under-represented)

### Seed Distribution Audit ($S = 3$, Target: 50 each)
* Seed 41: 50 / 50 (100.0%)
* Seed 42: 50 / 50 (100.0%)
* Seed 43: 50 / 50 (100.0%)
* **Status:** **PASS** (Orthogonal balanced seed allocation)

### Form Distribution Audit ($N = 10$, Target: 15 each)
* `D1_01`: 15 / 15
* `D2_01`: 15 / 15
* `D3_01`: 15 / 15
* `D4_01`: 15 / 15
* `D5_01`: 15 / 15
* `D6_01`: 15 / 15
* `D7_01`: 15 / 15
* `D8_01`: 15 / 15
* `D9_01`: 15 / 15
* `D10_01`: 15 / 15
* **Status:** **PASS** (Completely balanced form coverage)

---

## 3. Environment & Isolation Invariants

### 3.1 Browser Isolation
* **Requirement:** Every single trial must execute in a freshly allocated, isolated Playwright browser context (`await browser.new_context()`), closed immediately upon trial completion.
* **Verification:** Confirmed via runner architecture (`runner_11_7.py` line 162). Zero cookies, local storage, or DOM state persisted across trials.
* **Status:** **PASS**

### 3.2 State Restoration Verification
* **Requirement:** All probing actions in exploratory variants ($V_1, V_3, V_4$) must restore form controls to their pre-probe baseline state before subsequent actions.
* **Verification:** Baseline state verified prior to execution; restoration action dispatched and verified post-probe. 100% of exploratory probes recorded successful restoration.
* **Status:** **PASS**

### 3.3 Symmetric Task Completion Detection
* **Requirement:** Completion detection must verify affirmative submission confirmation and strictly reject error banners, validation warnings, or substring matching in error containers.
* **Verification:** `BaseAgent.is_task_complete` checks for `#confirmation_message` / `#success_banner` visibility while rejecting presence of `#error_status` / `#validation_summary`.
* **Result:** Zero baseline false positives observed across all 120 baseline trials ($V_0, V_1, V_2, V_3$ TSR = 0.0%).
* **Status:** **PASS**

---

## 4. Methodological Compliance & Epistemic Statement

* **Unit of Analysis Discipline:** Statistical claims are evaluated strictly at the form level ($N = 10$). Replicate seeds on identical HTML forms are properly treated as repeated measures, preventing inflated degrees of freedom.
* **Pre-Registration Integrity:** All outcome metrics, primary comparisons ($V_4$ vs $V_0$), statistical tests (Wilcoxon signed-rank, exact permutation), and confidence intervals (clustered bootstrap $B=2,000$) were specified in `PREREGISTERED_ANALYSIS.md` prior to executing data analysis.
* **Negative Result Retention:** Persistent failures on `D3_01` and `D9_01` are preserved, analyzed, and attributed to the theoretical limits of Order-1 atomic probing with baseline restoration, rather than being concealed or post-hoc excluded.

**Overall Audit Determination:** **CERTIFIED PASS**

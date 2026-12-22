# FormPilot State Synchronization and Context Integrity Audit Report

## 1. Executive Summary

During validation of Phase 13A (Natural Task + Live URL Autofill), an audit of execution state identified a severe state desynchronization and cross-scenario contamination defect. A session configured for the Corporate Wire Transfer task displayed dependencies from D5 (`loan_structure` -> `guarantor_id`), hypotheses from D1 (`applicant_type` -> `university`), and unpopulated inputs in the live viewport despite indicating status `COMPLETE`.

This audit document details the root causes identified, architectural repairs applied, and verification evidence confirming that the system upholds the fundamental invariant:
```
BROWSER DOM STATE == BACKEND AGENT STATE == PRODUCT EVENT STATE == DISPLAYED UI STATE
```

---

## 2. Forensic Investigation & Root Cause Identification

### Root Cause 1: Frontend State Retention Across Scenario Selection (`frontend/product.js`)
* **Finding:** Selecting a preset pill updated `inputTargetUrl.value`, `liveFormFrame.src`, and header titles, but did not reset the activity stream, discovered dependencies, epistemic triad cards, or deduplication sets.
* **Impact:** If a user ran D5 (Conditional Loan) and then clicked D2 (Corporate Wire Transfer), the right-hand panel retained all D5 dependency cards and historical logs.
* **Repair:** Implemented `resetWorkspaceState()` invoked automatically on both preset pill selection and Start button clicks.

### Root Cause 2: Hardcoded Prior Fallback in Semantic Provider (`asd_agent/probing/llm_provider.py`)
* **Finding:** `MockLLMProvider.__init__` assigned a default `canned_response_json` containing `applicant_type` and `university`.
* **Impact:** In non-credentialed environments (where AWS Bedrock credentials are not present), every prompt returned this canned response regardless of prompt content, emitting `applicant_type` hypotheses into banking or cargo forms.
* **Repair:** Initialized `canned_response_json` to `None` by default. Added prompt-aware keyword dispatching and dynamic fallback parsing that extracts visible `<select>` options and unfulfilled goals directly from the prompt.

### Root Cause 3: Observation Schema Disconnect in Hypothesis Generator (`asd_agent/probing/hypothesis_generator.py`)
* **Finding:** `SemanticHypothesisGenerator` accepted candidate probes and hypothesized edges without verifying whether referenced fields existed in the active form observation.
* **Impact:** Hallucinated or replayed field identifiers could propagate into active agent state.
* **Repair:** Added strict observation schema filtering: candidate probes and hypothesized edges are discarded if their target or source is absent from `request.observation.fields`.

### Root Cause 4: Duplicate Rule Verification Emission (`backend/orchestrator.py`)
* **Finding:** `_run_discovery` emitted `VERIFY` events without verifying if a rule signature `(source, target, condition_value)` was already confirmed.
* **Impact:** Emitted repeated "State effect confirmed" notices in activity logs.
* **Repair:** Implemented `confirmed_rule_signatures` set tracking and unique `effect_id` (`EFF_<source>_<target>_<value>`) generation, ensuring exactly-once emission.

### Root Cause 5: Unverified Post-Fill Action Confirmation (`backend/orchestrator.py`)
* **Finding:** `_run_execution` emitted `FILL` events with `"verified": True` without checking the live browser DOM.
* **Impact:** Phantom completion occurred when actions failed silently or lagged behind.
* **Repair:** Added post-fill DOM evaluation using `page.evaluate(...)` to verify `actual_value == expected_value` before confirming fill success.

### Root Cause 6: Pre-Submission Affirmative Detection (`backend/orchestrator.py`)
* **Finding:** `is_task_complete` could trigger on transient messages before verifying an affirmative success banner.
* **Impact:** Status switched to `COMPLETE` prematurely while fields remained invalid.
* **Repair:** Added live DOM affirmative confirmation check ensuring success banners exist and error banners are absent before setting `ExecutionStatus.COMPLETE`.

---

## 3. Comparative Forensic Audit Matrix

| Verification Aspect | Prior Behavior (Defective) | Repaired Behavior (Verified) |
| :--- | :--- | :--- |
| **Preset Scenario Switch** | Retained old events, dependencies, and triad | Total workspace reset via `resetWorkspaceState()` |
| **Event Identification** | No unique IDs or session binding | `event_id`, `session_id`, `form_fingerprint`, `task_fingerprint` |
| **Event Deduplication** | Append all received WebSocket events | Exactly-once filtering using `seenEventIds` |
| **Rule Verification** | Repeated `VERIFY` events emitted | Deduplicated by rule signature; exactly-once UI insertion |
| **Semantic Hypotheses** | Hardcoded `applicant_type` on non-AWS runs | Dynamically scoped to visible form controls |
| **Field Filling** | Unconditionally marked `verified: True` | Evaluated against actual DOM value in live browser |
| **Form Completion** | Triggered from agent intention | Requires observable affirmative banner in DOM |
| **Developer Diagnostic** | Not available | Dedicated diagnostic footer in Research Mode |

---

## 4. Test Verification Summary

The repairs were verified across three dedicated test suites:

1. **`tests/test_session_isolation.py`:**
   - `test_session_orchestrator_initialization_zero_state`: PASS.
   - `test_hypothesis_context_isolation`: PASS.
   - `test_d1_d2_d1_sequential_isolation`: PASS. Proves zero cross-session contamination across sequential D1 -> D2 -> D1 executions.
2. **`tests/test_event_deduplication.py`:**
   - `test_unique_event_identifiers`: PASS.
   - `test_confirmed_rules_deduplication`: PASS.
   - `test_frontend_event_deduplication_contract`: PASS.
3. **`tests/test_browser_state_verification.py`:**
   - `test_fill_post_condition_dom_verification`: PASS.
   - `test_completion_requires_affirmative_banner_in_dom`: PASS.
   - `test_orchestrator_fill_event_structure`: PASS.

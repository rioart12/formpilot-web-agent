# FormPilot: Phase 14C Template Independence and Agent Flexibility Audit Report

**Date:** September 2026  
**Target Tracks:** Alexa+ Track & AWS Builder Mini Challenge  
**Status:** COMPLETE AND VERIFIED  
**Anti-Slop Rule:** Zero em dash characters across all text. Purely factual, evidence-based documentation.

---

## 1. Executive Summary

Phase 14C audited whether FormPilot's execution depends on selected example presets or templates.

The audit verified that FormPilot is template-independent:
1. Preset buttons in the UI are strictly client-side convenience shortcuts that populate text inputs.
2. The execution request sent to the backend contains only the target URL, the task instruction, and demo flags. No template identifier or scenario ID is transmitted.
3. The backend orchestrator initializes sessions in Product Mode with `scenario_id=None` and `form_id="CUSTOM_FORM"`.
4. Execution context (schema, field bindings, hypotheses, and state actions) is derived entirely from the live DOM of the target page and the natural language task text.

All 7 tests in the controlled validation matrix passed, and the entire repository test suite (173 tests) is green.

---

## 2. Runtime Path Trace and Audit Findings

### Runtime Path Tracing

```
User Input (URL input + Task textarea)
  │
  ▼
handleStartExecution() (frontend/product.js)
  │ Reads inputTargetUrl.value and inputTaskInstruction.value
  │ Transmits {url, task, demo_mode, mode}
  │
  ▼
POST /api/product/execute (backend/main.py)
  │ Sets SessionStartRequest(scenario_id=None, target_url=url, task_instruction=task)
  │ Calls start_session()
  │
  ▼
start_session() (backend/main.py)
  │ Detects scenario_id is None
  │ Sets form_id = "CUSTOM_FORM"
  │ Passes live URL and task directly to SessionOrchestrator
  │
  ▼
SessionOrchestrator.run(page) (backend/orchestrator.py)
  │ 1. URL safety validation
  │ 2. page.goto(target_url)
  │ 3. FormInspector.inspect_page(page) -> extracts live DOM schema
  │ 4. form_fingerprint recalculated from URL + live field IDs
  │ 5. TaskInterpreter.interpret_task(task, live_schema)
  │ 6. FieldMapper.map_intent_to_form(intent, live_schema)
  │ 7. ASDAgent initialized with mapped goals
  │ 8. Probing, state delta observation, live DOM filling, and verification
```

### Audit Findings

1. **Preset Pills Authority:**
   Preset pills only write strings to `#input-target-url` and `#input-task-instruction`. They carry no backend authority.

2. **Backend Form Isolation:**
   When `scenario_id=None`, `form_id` defaults to `"CUSTOM_FORM"`. The runtime fingerprint is recalculated on line 217 of `backend/orchestrator.py` using a SHA-256 hash of the target URL and sorted live DOM field IDs:
   `self.form_fingerprint = f"FORM_{hashlib.sha256((self.target_url + '_' + field_ids_str).encode()).hexdigest()[:8]}"`
   This guarantees that execution context is strictly bound to live page structure.

3. **Resolved Edge Case in Amount Parsing:**
   During evaluation of Test F (paraphrased phrasing: `"Send a corporate wire of 75000 USD to Acme Global Inc"`), `TaskInterpreter._interpret_deterministic` captured `"to"` instead of `"75000"` because the currency regex expected the currency marker before the number and captured trailing prepositions.
   The parser was updated in `backend/task_interpreter.py` to:
   - Recognize amounts placed before currency tokens (e.g. `75000 USD`).
   - Recognize `wire of [amount]` or `transfer of [amount]`.
   - Exclude grammatical prepositions (`to`, `for`, `from`, `at`, `in`, `by`, `with`) from numeric candidates.

4. **UI Decoupling Enhancements:**
   - In `frontend/product.js`, direct keystrokes in `#input-target-url` or `#input-task-instruction` now immediately clear any `.active` class on preset pills, visually confirming to the user that custom inputs are active.
   - On `INSPECT`, `product.js` dynamically updates the form title display from `details.title` extracted directly from the live DOM, preventing stale preset names in the UI.

---

## 3. Controlled Test Matrix Results

A dedicated test suite (`tests/e2e/test_template_independence.py`) was created to execute the full Phase 14C verification matrix:

| Test ID | Description | Input Conditions | Expected Behavior | Result |
|:---|:---|:---|:---|:---:|
| **Test A** | Mismatched Template A | Template = Grant, URL = D2, Task = D2 Wire | Operates on D2 only; zero grant fields touched | **PASSED** |
| **Test B** | Mismatched Template B | Template = Wire, URL = D1, Task = D1 Scholarship | Operates on D1 only; zero wire fields touched | **PASSED** |
| **Test C** | Unbound Form Execution D2 | form_id = "CUSTOM_FORM", URL = D2, Task = D2 Wire | Successfully discovers and fills D2 | **PASSED** |
| **Test D** | Unbound Form Execution D1 | form_id = "CUSTOM_FORM", URL = D1, Task = D1 Scholarship | Successfully discovers and fills D1 | **PASSED** |
| **Test E** | Sequential Isolation | D1 -> D2 -> D1, all with form_id = "CUSTOM_FORM" | Zero cross-session contamination | **PASSED** |
| **Test F** | Natural Task Paraphrase | Alternate phrasing on D2 URL with "CUSTOM_FORM" | Maps fields correctly despite syntax shift | **PASSED** |
| **Test G** | In-Browser UI Test | User modifies URL and Task without touching Examples row | Executes newly entered inputs; ignores examples | **PASSED** |

---

## 4. Full Verification Summary

| Test Suite | Command | Result | Duration |
|:---|:---|:---:|:---:|
| **Template Independence Suite** | `python -m pytest tests/e2e/test_template_independence.py -v` | **7 / 7 Passed (100%)** | 69.32 s |
| **Product E2E Flow Suite** | `python -m pytest tests/e2e/test_formpilot_product_flow.py -v` | **8 / 8 Passed (100%)** | 44.37 s |
| **Dedicated MCP Suite** | `python -m pytest tests/test_mcp*.py -v` | **27 / 27 Passed (100%)** | 27.11 s |
| **Full Repository Test Suite** | `python -m pytest tests/ -v` | **173 / 173 Passed (100%)** | 293.65 s |

---

## 5. Architectural Conclusion

FormPilot is completely template-independent. Presets are strictly UI-side helpers. FormPilot relies exclusively on:
1. Target URL
2. Natural-language task
3. Live DOM structure discovered through browser inspection and Active State-Effect Discovery

# AUDIT REPORT: PROBE TELEMETRY & EVALUATION DISCREPANCIES

**Date:** 2026-09-21  
**Auditor:** Adversarial Experimental Reviewer  
**Subject:** RandomProbe Telemetry Inconsistencies (`TSR = 16.7%`, `Avg Probes = 0.0`)  
**Scope:** `experiments/pilot/smoke_runner.py`, `asd_agent/agents/random_explorer.py`, `asd_agent/agents/base_agent.py`

---

## 1. Executive Summary of Anomalies

In the Phase 11.5 smoke experiment on repaired forms D1–D6, `RandomProbe` reported:
* **Task Success Rate:** 16.7% (1 of 6 runs succeeded, specifically `D1_01`).
* **Average Probes Executed:** 0.0.

This presented two immediate contradictions:
1. How could an agent named `RandomProbe`, configured with `max_exploration_actions = 6`, execute zero probes across all runs?
2. How could a random exploration agent with verified restoration solve `D1_01` (which strictly requires `grant_code`, a field hidden until `academic_track` = `"Postdoctoral Research"`) without retaining any probed state?

A line-by-line inspection of run traces, agent code, and evaluation logic uncovered two distinct implementation defects that explain both anomalies completely.

---

## 2. Root Cause 1: Telemetry Attribute Naming Mismatch (`Avg Probes = 0.0`)

### Investigation
In `smoke_runner.py` (lines 215–216):
```python
probe_cost = getattr(agent, "probe_count", 0)
completion_steps = agent.step_count
```
The runner queries `getattr(agent, "probe_count", 0)` to quantify how many exploratory probes were executed by the agent.

In `ASDAgent` (`asd_agent/agents/asd_agent.py`):
```python
self.probe_count = 0  # Incremented during discovery phase
```

In `RandomExplorationAgent` (`asd_agent/agents/random_explorer.py`):
```python
self.max_exploration_actions = max_exploration_actions
self.exploration_count = 0  # Incremented during run loop
self.restoration_failures = 0
```
When `RandomExplorationAgent` executed exploration steps, it incremented `self.exploration_count`:
```python
self.step_count += 2  # Exploration action + Restoration action
self.exploration_count += 1
```

### Empirical Trace Evidence
Inspection of `SMOKE_RandomProbe_D1_01_100098.jsonl` demonstrates that `RandomProbe` physically executed **6 distinct exploration actions** and **6 corresponding restoration actions** (12 steps total):
* Step 0: `select academic_track = "Industry"` (exploration)
* Step 1: `select academic_track = ""` (restoration, verified=true)
* Step 2: `fill applicant_name = "TestProbe"` (exploration)
* Step 3: `fill applicant_name = ""` (restoration, verified=true)
* Step 4: `fill applicant_name = "TestProbe"` (exploration)
* Step 5: `fill applicant_name = ""` (restoration, verified=true)
* Step 6: `select academic_track = "Industry"` (exploration)
* Step 7: `select academic_track = ""` (restoration, verified=true)
* Step 8: `select academic_track = "Undergraduate"` (exploration)
* Step 9: `select academic_track = ""` (restoration, verified=true)
* Step 10: `fill institution = "TestProbe"` (exploration)
* Step 11: `fill institution = ""` (restoration, verified=true)

### Finding
`RandomProbe` physically executed 6 exploratory probes. However, because its internal counter was named `exploration_count` instead of `probe_count`, `getattr(agent, "probe_count", 0)` returned the default `0`. This was a telemetry aggregation defect, not an absence of probing.

---

## 3. Root Cause 2: Substring False Positive in Completion Detection (`TSR = 16.7%`)

### Investigation
In `SMOKE_RandomProbe_D1_01_100098.jsonl`, after exhausting its 6 exploratory actions at Step 11, `RandomProbe` transitioned to goal execution from user profile:
* Step 12: `fill applicant_name = "Dr. Robert Chen"` (execution)
* Step 13: `fill institution = "Stanford"` (execution)
* Step 14: `click submit_btn` (execution)

At this point, `academic_track` was empty (`""`), and `grant_code` had never been populated. The form's JavaScript submission handler executed:
```javascript
if (!nameVal || !instVal || !codeVal || track.value !== 'Postdoctoral Research') {
  err.style.display = 'block';
  return;
}
succ.style.display = 'block';
```
Because `codeVal` was empty and `track.value` was empty, the submission failed. The browser displayed `#error_status`:
```html
<div id="error_status" class="error-msg">Please complete all required fields before submitting.</div>
```
`StateExtractor` extracted `#error_status` into `observation.active_alerts`.

Then `BaseAgent.is_task_complete` evaluated the observation:
```python
for alert in observation.active_alerts:
    if any(w in alert.lower() for w in ["success", "submitted", "registered", "approved", "complete", "saved"]):
        return True
```

### Empirical Proof of Defect
The error message:
`"Please complete all required fields before submitting."`
contains the substring **`"complete"`**.

The agent failed submission, was shown an error banner telling it that the submission was incomplete, and the evaluator evaluated `"complete"` $\in \text{alert}$, recording `task_success = True`!

We reproduced this directly in a headless browser test:
```text
Incomplete submission -> succ_visible: False, err_visible: True
Prior is_task_complete: True   <-- FALSE POSITIVE BUG
Hardened is_task_complete: False <-- CORRECT
```

### Finding
`RandomProbe` did NOT solve `D1_01`. It suffered an unhandled form submission failure, received an error banner, and was incorrectly credited with task success because the keyword `"complete"` was present in the error message. The true TSR of `RandomProbe` across D1–D6 is **0.0%**.

---

## 4. Codebase Fixes Committed

1. **Standardized `probe_count` Telemetry:**
   Declared `self.probe_count = 0` in `BaseAgent.__init__`. Updated `RandomExplorationAgent` to increment `self.probe_count += 1` on every exploration probe, ensuring universal telemetry parity with `ASDAgent`.
2. **Hardened `is_task_complete` Against Error Banners:**
   `BaseAgent.is_task_complete` was updated to explicitly reject any alert matching error/requirement indicators (`"error"`, `"failed"`, `"rejected"`, `"please"`, `"invalid"`, `"missing"`, `"mandate"`, `"required"`) before evaluating affirmative success phrases (`"success"`, `"submitted successfully"`, `"application approved"`, etc.).
3. **Automated Verification:**
   Tested both incomplete and complete submissions on `d1_01`: incomplete submissions now strictly evaluate to `False`, while legitimate submissions evaluate to `True`.

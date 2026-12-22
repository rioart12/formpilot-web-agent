# FormPilot State Synchronization and Context Integrity Architecture

## 1. Architectural Guarantee

FormPilot operates under a strict four-plane synchronization guarantee:

```
BROWSER DOM STATE == BACKEND AGENT STATE == PRODUCT EVENT STATE == DISPLAYED UI STATE
```

Every state mutation, epistemic hypothesis, discovered rule, and activity log entry is deterministically scoped to the active execution context. Cross-scenario state contamination, replayed events, and phantom completion statuses are structurally prohibited across the stack.

---

## 2. Multi-Plane State Flow

The following diagram illustrates how execution state flows across all four architectural planes without data leakage:

```mermaid
flowchart TD
    subgraph Browser ["1. Browser DOM Plane"]
        DOM["Live HTML Form (Playwright / Iframe)"]
        Inputs["Field Values & Visibility"]
        Banner["Submission Affirmation Banner"]
    end

    subgraph Agent ["2. Backend Agent Plane"]
        Orchestrator["Session Orchestrator"]
        GoalTracker["Goal Tracker"]
        BehavioralGraph["Empirical Behavioral Graph"]
        HypothesisGen["Semantic Hypothesis Generator"]
    end

    subgraph Events ["3. Product Event Bus Plane"]
        Broadcaster["WebSocket Broadcaster"]
        EventLog["Session Event Log (event_id, effect_id)"]
    end

    subgraph UI ["4. Displayed Workbench Plane"]
        Workbench["Dual-Pane Workbench"]
        Triad["Epistemic Triad (Hypo / Delta / Verified)"]
        Learned["Discovered Dependencies"]
        Activity["Activity Stream (Deduplicated)"]
    end

    DOM -->|"Inspect Schema & DOM Mutation"| Orchestrator
    Orchestrator -->|"Probe & Fill Actions"| Inputs
    Inputs -->|"Post-Fill DOM Verification"| Orchestrator
    Banner -->|"Affirmative Banner Check"| Orchestrator

    Orchestrator -->|"Generate Scoped Hypotheses"| HypothesisGen
    Orchestrator -->|"Add Verified Evidence"| BehavioralGraph
    Orchestrator -->|"Emit Scoped Events"| EventLog

    EventLog -->|"Push JSON Events"| Broadcaster
    Broadcaster -->|"session_id & event_id Filter"| UI
    UI -->|"DOM Synchronization"| DOM
```

---

## 3. Session Context and Deterministic Fingerprints

Every execution session possesses an isolated identity computed at session instantiation and refined following page inspection:

1. **Session Identifier (`session_id`):**
   - Format: `SES_<hex8>` (e.g., `SES_8ff131f2`).
   - Globally unique per execution run.
   - Assigned to all WebSocket messages and telemetry records.
2. **Task Fingerprint (`task_fingerprint`):**
   - Format: `TASK_<sha256(normalized_task)[:8]>`.
   - Binds the session strictly to the user's specific natural-language prompt.
3. **Form Fingerprint (`form_fingerprint`):**
   - Initial format: `FORM_<sha256(url + form_id)[:8]>`.
   - Post-inspection format: `FORM_<sha256(url + sorted_field_ids)[:8]>`.
   - Guarantees that events generated for Form A can never be consumed by Form B.

```json
{
  "event_id": "EVT_7b32d01e9a",
  "session_id": "SES_8ff131f2",
  "form_fingerprint": "FORM_3a91c0d4",
  "task_fingerprint": "TASK_5e10bf22",
  "type": "VERIFY",
  "status": "VERIFY",
  "timestamp": "14:22:15",
  "summary": "State effect confirmed: transfer_type = 'Commercial Treasury' reveals swift_routing",
  "details": {
    "effect_id": "EFF_transfer_type_swift_routing_Commercial Treasury",
    "source": "transfer_type",
    "target": "swift_routing",
    "effect": "REVEALS",
    "condition_value": "Commercial Treasury"
  }
}
```

---

## 4. Zero-Leakage Session Lifecycle

### 4.1 Backend Session Initialization
When a session is created (`SessionOrchestrator.__init__`):
- `events_log` is initialized as a fresh empty list (`[]`).
- `confirmed_rules` is initialized as a fresh empty list (`[]`).
- `confirmed_rule_signatures` is initialized as an empty set (`set()`).
- `active_hypothesis` is set to `None`.
- `recent_delta` is set to `None`.
- `metrics` are reset to 0 (`steps=0, probes=0, confirmed_edges=0`).
- Playwright allocates an entirely new browser context (`browser.new_context()`), preventing cookie, storage, or DOM caching between runs.

### 4.2 Frontend Workspace Clean Reset
In `frontend/product.js` and `frontend/app.js`:
- Invoked whenever a preset scenario pill is clicked or the Start button is pressed.
- Empties the activity stream container (`innerHTML = ""`).
- Clears learned dependencies (`discoveredDependencies = []`).
- Clears the event deduplication set (`seenEventIds.clear()`).
- Resets the Epistemic Triad cards (`triadHypoText`, `triadDeltaBefore`, `triadDeltaAfter`, `triadConfirmedText`) to neutral standby text.
- Hides the pre-submission confirmation card and completion modals.

### 4.3 WebSocket Message Filtering
The frontend event handler (`handleProductEvent`) enforces two hard filters:
1. **Session Identity Check:** Discards any event whose `evt.session_id !== currentSessionId`.
2. **Exactly-Once Deduplication:** Tracks received `event_id` values in `seenEventIds`. If an `event_id` was previously processed, it is immediately discarded.

---

## 5. Epistemic Prior Isolation

A critical finding of the audit was that fallback semantic priors previously defaulted to a hardcoded applicant scholarship hypothesis. Under the repaired architecture:

1. **Context-Aware Prior Extraction:**
   - Fallback semantic reasoning parses visible `<select>` controls and unfulfilled user profile goals directly from the observation prompt.
   - Known benchmark domains (e.g., Wire Transfer, Hazardous Cargo, Loan Structure) only activate when matching fields exist in the active form observation.
2. **Strict Observation Schema Validation:**
   - In `SemanticHypothesisGenerator.generate_hypotheses`, every candidate probe and hypothesized dependency is validated against `request.observation.fields`.
   - If a probe targets a field absent from the current DOM, it is dropped.
   - If a hypothesis references a source field absent from the current DOM, it is dropped.

---

## 6. Live DOM Post-Fill and Completion Verification

FormPilot prohibits claiming action success without live browser verification:

### 6.1 Post-Fill DOM Verification
After executing `_run_execution_step`:
1. The orchestrator inspects the actual DOM element using `page.evaluate(...)`.
2. Compares `actual_dom_val` with the intended fill value `act.value`.
3. Sets `verified: True` in the `FILL` event record only when the DOM value matches.

### 6.2 Affirmative Submission Verification
A session may only transition to `ExecutionStatus.COMPLETE` when:
1. All required profile fields are satisfied.
2. The submission button was triggered.
3. Live DOM evaluation confirms an active affirmative confirmation banner (e.g., "submitted", "approved", "confirmed", "authorization granted").
4. If an error banner is present or no affirmative indicator exists, completion is blocked.

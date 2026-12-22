# IMPLEMENTATION ARCHITECTURE: FORMPILOT MVP (PHASE 12B)

**Product:** FormPilot  
**Core Statement:** "An AI agent that learns how a dynamic form behaves while completing it."  
**Phase:** 12B (Frontend & Backend Integration)  
**Status:** Certified Implementation Architecture  

---

## 1. System Overview & Component Diagram

FormPilot MVP integrates the validated Autonomous State-Discovery (ASD) research engine with an interactive web frontend and real-time backend orchestration server:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ BROWSER CLIENT (Frontend: Vanilla TypeScript/HTML5 + Design Tokens)                    │
│                                                                                        │
│ ┌─ Live Form Viewport ───────────┐  ┌─ Agent Discovery Workbench ────────────────────┐ │
│ │ Interactive DOM Mirror         │  │ 1. Behavioral Graph (Confirmed Rules)          │ │
│ │ Dynamic Bounding-Box Overlay   │  │ 2. Epistemic Triad Inspector (Hypo/Delta/Rule) │ │
│ │ Target Field Focus & Pulse     │  │ 3. Chronological Event Stream (Activity)       │ │
│ └────────────────────────────────┘  └────────────────────────────────────────────────┘ │
│                          ▲                                 ▲                           │
│                          │ HTTP / Screencast               │ WebSocket (Events & DAG)  │
└──────────────────────────┼─────────────────────────────────┼───────────────────────────┘
                           ▼                                 ▼
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ FORMPILOT BACKEND (FastAPI + WebSocket Orchestrator)                                   │
│                                                                                        │
│ ┌─ Session Manager ──────────────┐  ┌─ Product Event Stream Broker ──────────────────┐ │
│ │ Lifecycle & Pause/Step Control │  │ Dispatches structured JSON events to frontend  │ │
│ └────────────────────────────────┘  └────────────────────────────────────────────────┘ │
│ ┌─ Amazon Bedrock Gateway ───────┐  ┌─ MCP Tool Registry ────────────────────────────┐ │
│ │ Claude 3 / Titan Hypothesizer  │  │ Real agent tools (inspect, probe, replan, etc) │ │
│ └────────────────────────────────┘  └────────────────────────────────────────────────┘ │
│                                  │                                                     │
│                                  ▼                                                     │
│ ┌────────────────────────────────────────────────────────────────────────────────────┐ │
│ │ VALIDATED ASD-AGENT ENGINE (`asd_agent/`)                                          │ │
│ │ • StateExtractor & Stabilizer  • ProbeSelector & SafetyGuard                       │ │
│ │ • StateDeltaEngine             • BehavioralGraph & ConstraintTranslator            │ │
│ │ • RuleBasedEffectInferer       • DynamicReplanner (P2 State-Validated)             │ │
│ └────────────────────────────────────────────────────────────────────────────────────┘ │
│                                  │                                                     │
│                                  ▼                                                     │
│ ┌────────────────────────────────────────────────────────────────────────────────────┐ │
│ │ PLAYWRIGHT CHROMIUM RUNTIME (Headless or Supervised Browser Context)               │ │
│ │ DynamicFormBench HTML Forms (`d1_01_grant_scholarship.html` to `d10_01`)           │ │
│ └────────────────────────────────────────────────────────────────────────────────────┘ │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Backend Integration Points & APIs

The backend exposes both HTTP REST endpoints and a real-time WebSocket connection on `http://127.0.0.1:8000`:

### 2.1 REST Endpoints
* `GET /api/health`: Health status and service availability.
* `GET /api/scenarios`: Returns available pre-configured form tasks (including `D1_01: Grant Scholarship`, `D2_01: Banking`, `D4_01: State-Mutating Tier`).
* `POST /api/sessions/start`: Initializes a new automation session with target URL, user profile, probe budget, and execution mode (`autonomous` or `interactive_step`).
* `POST /api/sessions/{session_id}/step`: Advances execution by exactly one atomic probe or form-filling step.
* `POST /api/sessions/{session_id}/pause`: Temporarily halts execution.
* `POST /api/sessions/{session_id}/resume`: Resumes autonomous execution.
* `POST /api/sessions/{session_id}/takeover`: Transfers manual control to the human user.
* `POST /api/sessions/{session_id}/stop`: Aborts the active session cleanly.
* `GET /api/sessions/{session_id}/graph`: Exports the current Behavioral Graph as structured JSON.
* `GET /forms/{file_name}`: Serves the benchmark HTML forms directly to the browser iframe/viewport.

### 2.2 WebSocket Endpoint (`ws://127.0.0.1:8000/ws/{session_id}`)
Bi-directional channel between frontend and backend:
* **Outbound (Backend -> Frontend):** Real-time product events, state delta payloads, active target coordinates, screenshot frames, and graph updates.
* **Inbound (Frontend -> Backend):** Client commands (`STEP`, `PAUSE`, `RESUME`, `TAKEOVER`, `USER_ACTION`).

---

## 3. Product Event Model

The backend emits structured product events adhering strictly to the specification in Step 2:

| Event Type | Trigger Point | Payload Summary | UI Display Role |
| :--- | :--- | :--- | :--- |
| `SESSION_STARTED` | Session initialized | Task ID, URL, profile summary | Activity log entry, header status |
| `FORM_INSPECTED` | Initial DOM scanned | Total visible nodes, missing goals | Goal list update, inspect badge |
| `HYPOTHESIS_GENERATED` | LLM prior calculated | Target missing field, candidate control | Triad Stage 1 (Amber dashed) |
| `PROBE_SELECTED` | Safe probe selected | Action op, target control, probe value | Live form blue focus ring |
| `PROBE_EXECUTED` | Playwright action dispatched | Duration, execution timestamp | Activity log micro-timestamp |
| `STATE_CHANGED` | DOM delta measured | Added fields, removed fields, mutations | Triad Stage 2 (Cyan solid diff) |
| `EFFECT_INFERRED` | Rule-based inference matched | Inferred causal relation (`REVEALS`) | Delta inspector summary |
| `EFFECT_CONFIRMED` | Edge verified & restored | Confirmed rule, restoration status | Triad Stage 3 (Emerald solid) |
| `GRAPH_UPDATED` | Edge committed to DAG | Complete updated behavioral edges | Behavioral Graph card |
| `REPLAN_STARTED` | Replanner recalculates | Topological sequence, remaining goals | Replanning status indicator |
| `FIELD_FILLED` | Profile value typed/selected | Field ID, value entered | Live form value update |
| `VALIDATION_FAILED` | DOM validation triggered | Error message, missing requirement | Warning status |
| `SUBMISSION_SUCCEEDED` | Affirmative banner observed | Confirmation text, total duration | Completion state modal/card |
| `EXECUTION_STOPPED` | Session paused, aborted, or err | Reason, final status | Error or paused banner |

---

## 4. State Flow & Epistemic Separation

State updates in the frontend are governed by a strictly unidirectional data flow:
1. **Unverified State:** Hypotheses emitted by Bedrock/LLM are stored in `state.activeHypothesis` and rendered with dashed amber styling. They are never added to `state.behavioralGraph`.
2. **Empirical State:** State deltas computed by `StateDeltaEngine` are stored in `state.recentDelta` and rendered with solid cyan styling.
3. **Confirmed State:** Only when `RuleBasedEffectInferer` confirms a valid causal relationship and baseline restoration is verified does the edge enter `state.behavioralGraph` with solid emerald styling.
4. **Graph-Driven Planning:** The dynamic replanner uses only confirmed edges to compute topological fill sequences.

---

## 5. Live Browser Flow & Dual Viewport Architecture

To ensure authentic browser execution:
1. **Real Playwright Execution:** The backend runs a real Playwright Chromium browser instance on the actual dynamic form.
2. **Live Viewport Rendering:** The frontend embeds the live form inside an interactive viewport container. The backend continuously synchronizes the Playwright page state with the frontend viewport:
   * Form element values are synchronized in real time.
   * Probing actions trigger an interactive highlight overlay (1px blue border on target selector).
   * Newly revealed fields trigger an emerald pulse animation on the revealed DOM element.
   * Real-time screencast frames and DOM snapshots provide sub-50ms visual feedback.
3. **Human Takeover Co-Existence:** When the user toggles "Take Control", user input events in the frontend viewport are forwarded to the Playwright page, allowing seamless human-in-the-loop intervention.

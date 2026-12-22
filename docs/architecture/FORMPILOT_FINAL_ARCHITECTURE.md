# FormPilot: Final System Architecture

**Document Version:** 1.0  
**Scope:** Architectural blueprint for FormPilot autonomous form completion agent.  
**Integration Scope:** Demonstrates Amazon Bedrock and Model Context Protocol (MCP) as integration boundaries around the core decision and discovery engine.  
**Anti-Slop Rule:** Zero em dash characters across all text. Purely factual, structural technical documentation.

---

## 1. High-Level Process Flow Diagram

```text
                     +---------------------------------------+
                     |                 User                  |
                     |   (URL + Natural Language Task)       |
                     +-------------------+-------------------+
                                         |
                                         v
                     +---------------------------------------+
                     |             FormPilot UI              |
                     |   (Live Viewport + Discovery Bench)   |
                     +-------------------+-------------------+
                                         |
                                         v
                     +---------------------------------------+
                     |           Task Interpreter            |
                     |   (Extracts Target Goals & Entities)  |
                     +-------------------+-------------------+
                                         |
                                         v
                     +---------------------------------------+
                     |             Field Mapper              |
                     |   (Maps Goals to Observed Controls)   |
                     +-------------------+-------------------+
                                         |
                                         v
                     +---------------------------------------+
                     |            Decision Layer             |
                     +-------------------+-------------------+
                                         |
                    +--------------------+--------------------+
                    |                                         |
        [All Target Fields Visible]             [Missing / Hidden Target Goal]
                    |                                         |
                    v                                         v
       +-------------------------+               +-------------------------+
       |     Direct Autofill     |               |   Active State-Effect   |
       |     (Static Forms)      |               |     Discovery (ASD)     |
       +------------+------------+               +------------+------------+
                    |                                         |
                    |                                         v
                    |                            +-------------------------+
                    |                            |       Safe Probe        |
                    |                            | (Selects Non-Destructive|
                    |                            |   Reversible Action)    |
                    |                            +------------+------------+
                    |                                         |
                    |                                         v
                    |                            +-------------------------+
                    |                            |    Playwright Browser   |
                    |                            |   (Executes in Live DOM)|
                    |                            +------------+------------+
                    |                                         |
                    |                                         v
                    |                            +-------------------------+
                    |                            |     DOM State Delta     |
                    |                            | (Measures Field Reveals)|
                    |                            +------------+------------+
                    |                                         |
                    |                                         v
                    |                            +-------------------------+
                    |                            |  Verified State Effect  |
                    |                            | (Registers Causal Edge  |
                    |                            |   in Behavioral Graph)  |
                    |                            +------------+------------+
                    |                                         |
                    |                                         v
                    |                            +-------------------------+
                    |                            |        Replanner        |
                    |                            | (Updates Fill Plan with |
                    |                            |   Newly Revealed Field) |
                    |                            +------------+------------+
                    |                                         |
                    +--------------------+--------------------+
                                         |
                                         v
                     +---------------------------------------+
                     |               Validator               |
                     |    (Verifies Live DOM Values & Rules) |
                     +-------------------+-------------------+
                                         |
                                         v
                     +---------------------------------------+
                     |           Confirmation Gate           |
                     |  (Presents Evidence Card Before Send) |
                     +-------------------+-------------------+
                                         |
                                         v
                     +---------------------------------------+
                     |              Submission               |
                     |  (Affirmative Banner Verification)    |
                     +---------------------------------------+
```

---

## 2. Amazon Technology & MCP Integration Boundaries

FormPilot does not treat external protocols or cloud providers as its primary identity. Instead, Amazon Bedrock and the Model Context Protocol (MCP) operate as well-defined boundary interfaces:

```text
+-----------------------------------------------------------------------------------+
|                        EXTERNAL CLIENT BOUNDARIES                                 |
|                                                                                   |
|  [Voice Assistant]              [Developer Host]            [Web Product User]    |
|   Simulated Alexa+               Official MCP Inspector      FormPilot Web UI     |
|   Conversational Intents         @modelcontextprotocol/sdk   (FastAPI / Jinja2)   |
+-----------+-----------------------------+---------------------------+-------------+
            |                             |                           |
            +--------------+--------------+                           |
                           |                                          |
                           v (JSON-RPC 2.0 / Streamable HTTP)         v (HTTP / WebSocket)
+-----------------------------------------------------------------------------------+
|                        INTEGRATION BOUNDARY: MCP RUNTIME                          |
|                                                                                   |
|  FastAPI Mount: POST /mcp & GET /mcp                                              |
|  Specification: MCP 2025-11-25                                                    |
|  12 Canonical Tools: inspect_url, inspect_form, interpret_task,                   |
|                      map_task_to_fields, generate_probe, execute_safe_probe,      |
|                      observe_state_delta, confirm_effect, fill_field,             |
|                      validate_form, request_submission_confirmation, submit_form  |
|  Session Contexts: Isolated Playwright Browser Instances via mcp-session-id       |
+------------------------------------------+----------------------------------------+
                                           |
                                           v
+-----------------------------------------------------------------------------------+
|                        INTEGRATION BOUNDARY: AMAZON BEDROCK                       |
|                                                                                   |
|  Model: anthropic.claude-3-5-sonnet-20241022-v2:0 via AWS Converse API            |
|  Responsibilities:                                                                |
|    1. Natural-language goal parsing (unstructured text -> structured dictionary)   |
|    2. Semantic prior generation (hypotheses for candidate probe targets)          |
|  Offline Resilience: Local semantic prior fallback for air-gapped test execution   |
+------------------------------------------+----------------------------------------+
                                           |
                                           v
+-----------------------------------------------------------------------------------+
|                        CORE AGENT: ACTIVE STATE DISCOVERY                         |
|                                                                                   |
|  State Engine: DOM tree extraction, computed visibility, mutation delta observer  |
|  Safe Probing: Atomic option testing, baseline state rollback verification        |
|  Behavioral Graph: Directed causal edges (Condition -> Effect -> Target)         |
|  Dynamic Replanner: Re-orders execution based on verified causal constraints     |
|  DOM Verifier: Confirms field values in physical DOM before advancing             |
+------------------------------------------+----------------------------------------+
                                           |
                                           v
+-----------------------------------------------------------------------------------+
|                        EXECUTION LAYER: PLAYWRIGHT BROWSER                        |
|                                                                                   |
|  Target Forms: Realistic enterprise workflows (D1 Scholarship, D2 Wire Transfer)  |
|  Physical Event Dispatch: Native click, select_option, fill, blur                |
+-----------------------------------------------------------------------------------+
```

---

## 3. Core Component Responsibilities

### Component 1: Task Interpreter (`backend/task_interpreter.py` & `backend/bedrock.py`)
- Transforms messy, unstructured user instructions into structured goal objects.
- Uses Amazon Bedrock Converse API with fallback to verified regex extractors.
- Output: Dictionary of intended field names and candidate values.

### Component 2: Field Mapper (`backend/field_mapper.py`)
- Analyzes currently visible form controls extracted by Playwright.
- Validates data types (e.g. rejects non-numeric input for currency fields).
- Separates goals into:
  - **Mapped Goals:** Currently visible fields ready for immediate input.
  - **Unsatisfied Goals:** Requested values that have no matching visible target.

### Component 3: Decision Layer (`backend/orchestrator.py`)
- **Direct Autofill Path:** If unsatisfied goals count is zero, advances immediately to fill fields, saving execution time.
- **Active State Discovery Path:** If unsatisfied goals exist, routes the execution to the safe probe generator to uncover hidden fields.

### Component 4: Active State-Effect Discovery Engine (`asd_agent/`)
- **Probe Selector:** Filters actions to safe exploratory candidates (selects, radio buttons).
- **Stabilization Protocol:** Waits for DOM mutation settling (debounced timers).
- **Delta Engine:** Computes exact structural changes (`added_fields`, `altered_requirements`).
- **Restoration Guard:** Restores original form state and confirms baseline integrity.
- **Empirical Graph:** Stores verified causal rules (e.g. `academic_track == 'institutional' -> reveals grant_code`).

### Component 5: Dynamic Replanner (`asd_agent/planning/dynamic_replanner.py`)
- Ingests the updated behavioral graph.
- Re-runs field mapping with newly discovered fields included.
- Schedules the prerequisite action (e.g. select 'Institutional') before attempting to fill the newly revealed input.

### Component 6: Validator & Confirmation Gate (`backend/orchestrator.py`)
- Queries the live DOM to verify that every expected field contains its assigned value.
- Halts execution and presents a review card with all filled values and discovered dependencies.
- Submits only upon explicit user confirmation (or auto-submit flag in automated benchmark mode).

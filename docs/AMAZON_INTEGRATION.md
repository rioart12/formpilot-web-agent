# AMAZON BEDROCK & ALEXA+ / MCP INTEGRATION (PHASE 12B)

**Product:** FormPilot  
**Phase:** 12B (Frontend & Backend Integration)  
**Status:** Certified Architecture & Technology Integration  

This document details the integration of Amazon Web Services (AWS) technologies within FormPilot: Amazon Bedrock for semantic prior reasoning and the Model Context Protocol (MCP) for Alexa+ and agentic tool invocation.

---

## 1. Amazon Bedrock: Semantic Prior Hypothesis Engine

FormPilot uses Amazon Bedrock as its semantic reasoning and hypothesis generation foundation.

### 1.1 Architecture & Role
```
Unfulfilled Profile Goals + Initial Visible Form Fields
                       │
                       ▼
            [ Amazon Bedrock Gateway ]
          (boto3: bedrock-runtime API)
                       │
        ┌──────────────┴──────────────┐
        ▼                             ▼
 Anthropic Claude 3            Amazon Titan Text
(anthropic.claude-3-sonnet)   (amazon.titan-text-express)
        │                             │
        └──────────────┬──────────────┘
                       │
                       ▼
       Structured Prior Hypotheses (JSON)
          [Evidence Level 0: Unverified]
                       │
                       ▼
         [ Risk-Aware Probe Selector ]
         (Safe Action Generation & Score)
```

### 1.2 Core Invariant: LLM Hypotheses are Never Authoritative
In FormPilot, an LLM suggestion is strictly treated as an unverified prior ($P_{\text{prior}}$). The system enforces this non-negotiable rule:
* **The LLM cannot declare that a field exists.**
* **The LLM cannot declare that a field is required.**
* **The LLM cannot add an edge to the Behavioral Graph.**
Only physical browser execution followed by deterministic DOM state extraction can promote a hypothesis into a confirmed behavioral rule.

### 1.3 Supported Bedrock Models
1. **Anthropic Claude 3 Sonnet (`anthropic.claude-3-sonnet-20240229-v1:0`):**
   Primary high-accuracy reasoning model for complex multi-field semantic attribution.
2. **Anthropic Claude 3 Haiku (`anthropic.claude-3-haiku-20240307-v1:0`):**
   Low-latency option for high-throughput automated probing.
3. **Amazon Titan Text Express (`amazon.titan-text-express-v1`):**
   Native AWS text completion model.

### 1.4 Graceful Fallback Architecture
In offline or local environments without active AWS credentials, `BedrockHypothesisProvider` (`backend/bedrock_provider.py`) automatically and transparently reverts to the verified heuristic semantic prior generator. This ensures:
* Zero runtime crashes if credentials expire.
* Full test suite reproducibility across local CI/CD environments.
* Clear informational logging notifying the user of fallback operation.

---

## 2. Alexa+ / Model Context Protocol (MCP) Integration

FormPilot implements a standard Model Context Protocol (MCP) tool server in `mcp/server.py`. This allows conversational agents (such as Alexa+ or Claude Desktop) to invoke FormPilot capabilities programmatically.

### 2.1 The 10 MCP Tools
Every MCP tool maps directly to a verified method in the ASD engine:

| Tool Name | Parameters | Engine Method | Description |
| :--- | :--- | :--- | :--- |
| `inspect_form` | None | `StateExtractor.extract_observation` | Returns visible fields, unfulfilled profile goals, and form completeness. |
| `get_form_state` | None | `StateExtractor.extract_observation` | Extracts full structural state of all inputs, tags, and attributes. |
| `generate_probe` | None | `ProbeSelector.select_probe` | Generates semantic priors and selects optimal safe probe. |
| `execute_safe_probe`| `target`, `value`, `op` | `ActionExecutor.execute_and_restore` | Dispatches probe with verified baseline restoration. |
| `observe_state_delta`| `target`, `value`, `op` | `StateDeltaEngine.compute_delta` | Measures physical DOM mutation following an action. |
| `confirm_effect` | `source`, `value`, `eff`, `target`| `BehavioralGraph.add_confirmed_edge` | Commits verified causal edge to Behavioral Graph. |
| `get_behavioral_graph`| None | `BehavioralGraph.get_confirmed_edges` | Exports all confirmed causal dependency rules. |
| `fill_field` | `target`, `value`, `op` | `ActionExecutor.execute_action` | Fills a single visible form field with profile value. |
| `validate_form` | None | `GoalTracker.get_blocked_goals` | Verifies whether all required fields are satisfied. |
| `submit_form` | `submit_target` | `BaseAgent.is_task_complete` | Dispatches submission and verifies confirmation banner. |

### 2.2 Conversational Flow via Alexa+
A user can issue conversational commands through Alexa+:
> *"Alexa, complete my scholarship application using FormPilot."*

Under the hood:
1. Alexa+ calls `initialize_session` with the user profile.
2. Alexa+ invokes `inspect_form`, discovers missing prerequisite fields.
3. Alexa+ invokes `generate_probe` and `execute_safe_probe`.
4. FormPilot streams real-time discovery events to the FormPilot web dashboard.
5. Once the behavioral graph is updated, Alexa+ calls `fill_field` in topological sequence and triggers `submit_form`.
6. Alexa+ announces: *"FormPilot has completed and submitted your scholarship application. One hidden requirement for grant code was discovered and satisfied."*

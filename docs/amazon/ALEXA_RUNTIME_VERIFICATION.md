# Alexa+ Runtime Verification, Web Simulator & Context Model

Target Track: Alexa+ Hackathon Track
Architecture: Remote MCP Server over Streamable HTTP (Spec 2025-11-25)

---

## 1. Executive Summary

This document specifies the integration between Amazon Alexa+ and the FormPilot self-hosted Model Context Protocol (MCP) server.

It details:
1. The remote onboarding and tool discovery procedure.
2. The end-to-end conversation workflow in the Alexa+ Web Simulator.
3. The vital architectural distinction between Alexa+ conversation context and FormPilot execution context.
4. Truthful documentation of local offline development constraints versus live developer environment access.

---

## 2. Alexa+ Conversation Context vs FormPilot Execution Context

A frequent architectural pitfall in agent integration is conflating the assistant conversation session with the backend browser execution context. FormPilot explicitly separates these two layers:

### A. Alexa+ Conversation Context
* Managed entirely by Amazon Alexa+ cloud infrastructure.
* Encompasses user speech recognition, slot resolution, dialog turns, and conversational state.
* The Alexa+ session ID (`amzn1.echo-api.session.<uuid>`) represents the user voice interaction lifespan.
* Alexa+ determines when to call external MCP tools based on user intent and tool descriptions.

### B. FormPilot Execution Context
* Managed internally by `FormPilotMCPServer` (`mcp/server.py`).
* Identified by an explicit execution handle (`session_id = MCP_<hex>`).
* Binds directly to:
  * Dedicated Playwright browser context and isolated page;
  * Task fingerprint (`task_fp`);
  * Form fingerprint (`form_fp`);
  * Empirical Behavioral Graph tracking causal dependencies;
  * Active state hypotheses and goal status.

### C. Binding Mechanism
When Alexa+ invokes FormPilot via MCP:
* Alexa+ passes `session_id` in tool parameters or relies on the `mcp-session-id` transport header.
* FormPilot returns `session_id` on first initialization (`session/initialize` or `inspect_url`).
* Subsequent tool calls within the same conversational turn reuse this handle to maintain DOM and graph state.

---

## 3. Alexa+ Web Simulator Conversation Flow

In an end-to-end Alexa+ interaction, the conversational turn unfolds as follows:

```text
User:
"Alexa, ask FormPilot to complete this grant application for Dr. Robert Chen at Stanford using lab grant code LAB-992."

Alexa+ Dialog Management:
1. Resolves Intent: CompleteFormIntent
2. Extracts Slots:
   - TargetURL: http://127.0.0.1:8000/forms/d1_01_grant_scholarship.html
   - ApplicantName: Dr. Robert Chen
   - Institution: Stanford
   - GrantCode: LAB-992

Alexa+ Tool Orchestration via Remote MCP (/mcp):
Step 1:  POST /mcp -> inspect_url(url)
Step 2:  POST /mcp -> inspect_form(session_id)
Step 3:  POST /mcp -> interpret_task(task_instruction)
Step 4:  POST /mcp -> map_task_to_fields(task_intent)
         [Result: grant_code is hidden in initial DOM]
Step 5:  POST /mcp -> generate_probe(session_id)
         [Hypothesis: academic_track="Postdoctoral Research" reveals grant_code]
Step 6:  POST /mcp -> execute_safe_probe(target, value)
         [Verification: grant_code added, baseline restored]
Step 7:  POST /mcp -> confirm_effect(source, condition_value, effect, target)
Step 8:  POST /mcp -> fill_field(applicant_name, "Dr. Robert Chen")
Step 9:  POST /mcp -> fill_field(institution, "Stanford University")
Step 10: POST /mcp -> fill_field(academic_track, "Postdoctoral Research")
Step 11: POST /mcp -> fill_field(grant_code, "LAB-992")
Step 12: POST /mcp -> validate_form(session_id)
Step 13: POST /mcp -> request_submission_confirmation(session_id)

Alexa+ Voice Response to User:
"I have completed the application for Dr. Robert Chen with institutional grant code LAB-992.
All 4 fields are validated in the DOM. Would you like me to submit the application now?"

User:
"Yes, submit it."

Alexa+ Final Tool Dispatch:
Step 14: POST /mcp -> submit_form(submit_target="submit_btn")
         [Affirmative submission banner observed in live DOM]

Alexa+ Final Voice Confirmation:
"Application submitted successfully. Affirmative confirmation banner verified."
```

---

## 4. Irreversible Action Safety Gate

In accordance with product safety policies:
* FormPilot never submits a form autonomously without an affirmative validation confirmation.
* The tool `request_submission_confirmation` provides structured metadata summarizing filled fields and discovered rules.
* The tool `submit_form` executes only after the review gate is satisfied.

---

## 5. Verification Status & Environment Limitations

Per Phase 14A.1 rules, status is classified truthfully:

| Integration Element | Verification Method | Status |
| :--- | :--- | :--- |
| MCP Protocol 2025-11-25 | Tested with official `@modelcontextprotocol/sdk` | **VERIFIED** |
| 12 Canonical Tools | Executed against live D1 scholarship form | **VERIFIED** |
| Streamable HTTP Transport | HTTP POST and SSE streaming verified | **VERIFIED** |
| Session Context Isolation | D1 -> D2 -> D1 isolation verified | **VERIFIED** |
| Simulated Alexa+ Path | Conversational adapter in `mcp/alexa_adapter.py` | **VERIFIED** |
| Live Amazon Alexa+ Console | Requires registered Amazon developer portal credentials | **NOT VERIFIED (ENVIRONMENT LIMITATION)** |

### Classification Verdict
**B: VERIFIED MCP, ALEXA+ ENVIRONMENT UNAVAILABLE**

The MCP server and conversational adapter are fully functional and protocol-compliant. Because live Amazon developer console credentials are not available in this offline local workspace, the verified simulation path serves as official proof of technological readiness as permitted by hackathon guidelines.

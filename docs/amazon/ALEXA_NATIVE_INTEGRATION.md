# FormPilot: Native Alexa+ Model Context Protocol (MCP) Integration Guide

**Document Version:** 1.0.0  
**Date:** September 22, 2026  
**Target Track:** Alexa+ Hackathon Track  
**Anti-Slop Rule:** Zero em dash characters across all text. Purely factual, evidence-based documentation.

---

## 1. Architecture

FormPilot connects to Alexa+ through an integration boundary built on the open Model Context Protocol (MCP) Specification `2025-11-25`. The Alexa+ cloud service acts as the conversational client, discovering and invoking FormPilot's 12 canonical tools hosted on a publicly reachable HTTPS Streamable HTTP endpoint.

```text
[User]
   │ Voice / Utterance
   ▼
[Amazon Alexa+ Cloud Service]
   │
   │ Dialog Management & Tool Selection
   ▼
[Alexa+ MCP Client]
   │
   │ JSON-RPC 2.0 over Streamable HTTP (Spec 2025-11-25)
   │ Public HTTPS Ingress (Cloudflare Tunnel / TLS 1.3)
   ▼
[POST /mcp (FormPilot FastAPI Router)]
   │
   │ Protocol Dispatcher & Session Scoping
   ▼
[FormPilotMCPServer (12 Canonical Tools)]
   │
   │ Dynamic Form Completion Engine
   ▼
[Playwright Browser Runtime] ──> [Live Dynamic Web Form]
```

Alexa+ serves as the conversational interface and task coordinator. FormPilot executes all physical DOM inspections, hypothesis generation, atomic exploratory probing, baseline restoration, causal graph tracking, autofill, and pre-submission confirmation checks.

---

## 2. Prerequisites

To run FormPilot and connect it to Alexa+:
* Python 3.10+ with project dependencies installed (`pip install -r requirements.txt`).
* Node.js v20+ with npm / npx for client tools and reverse proxy tunnel.
* Playwright browsers installed (`playwright install chromium`).
* Public HTTPS ingress tool (`cloudflared`, `ngrok`, or a public server with valid TLS certificate).
* Amazon Developer Account with Alexa+ Developer Preview / partner access (required for cloud add-on deployment and Web Simulator testing).

---

## 3. MCP Endpoint Configuration

FormPilot exposes its Streamable HTTP MCP transport at `/mcp`:
* **HTTP POST `/mcp`**: Primary bidirectional JSON-RPC 2.0 message exchange endpoint.
* **HTTP GET `/mcp`**: Server health metadata and Server-Sent Events (SSE) stream (`Accept: text/event-stream`).
* **Header Support**: Automatically mirrors `mcp-session-id`, `X-Forwarded-Proto`, and `X-Forwarded-For`.
* **Protocol Version**: Negotiated at `2025-11-25`.

### Local vs Remote Endpoints
* **Local Origin:** `http://127.0.0.1:8000/mcp`
* **Verified Public HTTPS Origin:** `https://mothers-greensboro-next-frequently.trycloudflare.com/mcp`

---

## 4. Alexa AI CLI Setup

The official Alexa AI command-line interface is used to register and deploy MCP add-ons to the Alexa+ developer workspace.

```bash
# Verify installation
alexa-ai --version

# Authenticate with Amazon Developer credentials
alexa-ai auth login
```

If the CLI executable is unavailable in your environment, verify whether your developer account has been granted access to the Alexa+ developer tooling preview.

---

## 5. Add-on Configuration (addon.json)

FormPilot provides a canonical manifest file [addon.json](file:///c:/Users/MyBook%20Hype%20AMD/OneDrive/Documents/hackathon%20parte%201/addon.json) in the project root:

```json
{
  "$schema": "http://json-schema.org/draft-07/schema#",
  "name": "FormPilot",
  "displayName": "FormPilot",
  "version": "1.0.0",
  "type": "mcp",
  "description": {
    "shortDescription": "Complete and safely interact with dynamic web forms from natural-language requests.",
    "fullDescription": "FormPilot is an autonomous agent that completes dynamic web forms by inspecting live DOM controls, mapping intent values, and discovering latent conditional dependencies via active state-effect discovery. It executes safe atomic probes, verifies physical DOM mutations, populates fields with affirmative verification, and enforces human confirmation before final submission."
  },
  "mcpServer": {
    "endpoint": "https://mothers-greensboro-next-frequently.trycloudflare.com/mcp",
    "transport": "streamable-http",
    "protocolVersion": "2025-11-25"
  },
  "examplePhrases": [
    "Complete this grant application for Dr. Robert Chen using LAB-992.",
    "Fill out the wire transfer form for Acme Global Inc for 75000 USD.",
    "Complete this application and handle any fields that appear after my selections."
  ],
  "privacyAndCompliance": {
    "privacyPolicyUrl": "https://mothers-greensboro-next-frequently.trycloudflare.com/privacy",
    "termsOfUseUrl": "https://mothers-greensboro-next-frequently.trycloudflare.com/terms",
    "isChildDirected": false,
    "containsAds": false
  },
  "mediaAssets": {
    "smallIcon": "assets/icon_108.png",
    "largeIcon": "assets/icon_512.png"
  }
}
```

---

## 6. Deployment Procedure

To deploy the development add-on to your Alexa+ developer console:

```bash
# 1. Start the FormPilot backend server
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

# 2. Expose the server over secure public HTTPS tunnel
npx cloudflared tunnel --url http://127.0.0.1:8000

# 3. Update the endpoint in addon.json with your active public HTTPS URL

# 4. Deploy the add-on to the Alexa+ developer console
alexa-ai addon deploy --manifest addon.json
```

Upon successful deployment, the CLI returns an add-on identifier and registers FormPilot's 12 MCP tools with Alexa+'s tool registry.

---

## 7. Web Simulator Testing

Once deployed, the add-on becomes available inside the official Amazon Alexa+ Web Simulator console:
1. Open the Alexa Developer Console and navigate to the Alexa+ Web Simulator tab.
2. Ensure the FormPilot add-on is enabled in the active test session.
3. Use text or voice input to trigger form completion tasks.

---

## 8. Example Conversation

### Turn 1: Initialization and Inspection
* **User:** "Alexa, ask FormPilot to fill out the research grant application for Dr. Robert Chen at Stanford."
* **Alexa+:** "I am inspecting the application form. I found fields for the applicant name, institution, and career track. The grant code input is currently hidden. FormPilot is testing whether selecting Postdoctoral Research reveals the grant code."
* **Underlying MCP Tool Calls:**
  - `inspect_url({"url": "..."})`
  - `session/initialize(...)`
  - `inspect_form({"session_id": "..."})`
  - `generate_probe({"session_id": "..."})`
  - `execute_safe_probe({"target": "academic_track", "value": "Postdoctoral Research", ...})`

### Turn 2: Providing Prerequisite / Missing Value
* **User:** "Yes, use grant code LAB-992."
* **Alexa+:** "Selecting Postdoctoral Research revealed the grant code field. I have populated all fields with your verified information. Form validation has passed."
* **Underlying MCP Tool Calls:**
  - `fill_field({"target": "academic_track", "value": "Postdoctoral Research", ...})`
  - `fill_field({"target": "applicant_name", "value": "Dr. Robert Chen", ...})`
  - `fill_field({"target": "institution", "value": "Stanford University", ...})`
  - `fill_field({"target": "grant_code", "value": "LAB-992", ...})`
  - `validate_form({"session_id": "..."})`
  - `request_submission_confirmation({"session_id": "..."})`

### Turn 3: Pre-Submission Review and Final Submission
* **Alexa+:** "Would you like me to submit the grant application now?"
* **User:** "Yes, please submit."
* **Alexa+:** "Application submitted successfully. An affirmative confirmation banner was observed in the live page."
* **Underlying MCP Tool Calls:**
  - `submit_form({"submit_target": "submit_btn", "session_id": "..."})`

---

## 9. MCP Tool Execution Trace

Below is an excerpt of the raw JSON-RPC 2.0 messages exchanged over `POST /mcp` during the workflow:

```json
// Tool Call: inspect_form
{
  "jsonrpc": "2.0",
  "id": 101,
  "method": "tools/call",
  "params": {
    "name": "inspect_form",
    "arguments": {"session_id": "MCP_SES_991"}
  }
}

// Response
{
  "jsonrpc": "2.0",
  "id": 101,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "{\"status\":\"ok\",\"page_title\":\"Academic Research Grant Application\",\"total_fields\":4,\"total_visible_fields\":3,\"visible_field_ids\":[\"applicant_name\",\"institution\",\"academic_track\"],\"missing_goals\":[\"grant_code\"],\"all_goals_satisfied\":false}"
      }
    ],
    "isError": false
  }
}
```

---

## 10. Known Limitations

1. **Enterprise Environment Boundary:**
   Public developer access to the Alexa+ developer console and add-on deployment runtime requires Amazon partner credentials. In local test environments without active partner credentials, cloud deployment cannot complete.
2. **Local Form File Access:**
   When testing internal benchmark forms (`/forms/*.html`), the public tunnel routes requests to the local server, which safely resolves the files within the authorized repository directories.
3. **Audio Streaming:**
   The MCP server handles structured text and JSON-RPC payloads. Alexa+ performs speech-to-text and text-to-speech within its own cloud boundary.

---

## 11. Authentication Requirements

* **AWS Bedrock:** Requires `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, and `AWS_DEFAULT_REGION` (e.g. `us-east-1`). If credentials are not present, FormPilot activates a verified deterministic prior fallback.
* **Amazon Developer Console:** Requires an active Amazon developer account with Alexa+ Developer Preview permissions to execute `alexa-ai addon deploy`.
* **MCP Streamable HTTP:** Uses session token headers (`mcp-session-id`) for multi-tenant isolation.

---

## 12. Troubleshooting

1. **Connection Refused on Remote POST:**
   Verify that `uvicorn` is running on `127.0.0.1:8000` and the Cloudflare Tunnel process is active and reporting `QUIC connection successful`.
2. **Protocol Version Mismatch:**
   Ensure the client declares `protocolVersion: "2025-11-25"` during initialize. Older drafts are rejected with JSON-RPC error code `-32602`.
3. **Timeout on fill_field:**
   Ensure dynamic dependencies are satisfied before populating conditional fields. Probing must confirm the field is visible in the live DOM before dispatching fill actions.

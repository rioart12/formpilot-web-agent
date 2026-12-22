# Remote Deployment & HTTPS Tunneling Architecture for FormPilot MCP

Target Use Case: Remote MCP Client Interoperability & Alexa+ Cloud Integration
Transport: Streamable HTTP over TLS (HTTPS)

---

## 1. Remote Connectivity Requirement

For remote orchestrators and Amazon Alexa+ to discover and invoke FormPilot's MCP server, the server must be reachable via a publicly accessible HTTPS endpoint adhering to standard TLS 1.2+ protocols.

Local development addresses such as `http://127.0.0.1:8000` cannot be contacted by Amazon's cloud runtime directly. Therefore, an HTTPS reverse proxy or secure tunnel is required to bridge incoming remote requests to the local FormPilot backend.

---

## 2. Architecture Diagram

```text
[Internet / Alexa+ Developer Runtime / Remote MCP Client]
                       |
               HTTPS (Port 443)
                       v
[Secure Ingress Tunnel / Reverse Proxy (Cloudflare / ngrok / Caddy)]
                       |
             Loopback HTTP (Port 8000)
                       v
            [Uvicorn ASGI Server]
                       |
         [FastAPI Application: /mcp Router]
                       |
         [FormPilotMCPServer: 12 Tools]
                       |
         [Playwright Browser Automation]
```

---

## 3. Recommended Tunnel Configurations

### Option A: Cloudflare Tunnel (cloudflared)
Cloudflare Tunnels provide secure inbound routing without opening local router firewall ports:
```bash
# 1. Start FormPilot locally
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

# 2. Run cloudflared tunnel
cloudflared tunnel --url http://127.0.0.1:8000
```
This generates a dedicated public HTTPS URL, for example:
`https://formpilot-hackathon.trycloudflare.com`

The remote MCP endpoint becomes:
`https://formpilot-hackathon.trycloudflare.com/mcp`

### Option B: ngrok
```bash
ngrok http 8000
```
Provides:
`https://<subdomain>.ngrok-free.app/mcp`

### Option C: Caddy Reverse Proxy (Production Cloud VM)
```caddy
formpilot.yourdomain.com {
    reverse_proxy 127.0.0.1:8000
}
```

---

## 4. Reverse Proxy Header Preservation Contract

To ensure proper protocol negotiation and session continuity across reverse proxies, the proxy must pass standard forwarding headers:
* `Host`: The public domain name.
* `X-Forwarded-Proto`: Set to `https`.
* `X-Forwarded-For`: The originating client IP address.
* `mcp-session-id`: Mirrored without stripping to allow session tracking.

FormPilot's `tests/test_mcp_remote_contract.py` validates that these proxy headers are correctly handled.

---

## 5. Environment Variables & Security Settings

| Variable Name | Default | Description |
| :--- | :--- | :--- |
| `AWS_DEFAULT_REGION` | `us-east-1` | AWS region for Bedrock runtime calls |
| `AWS_ACCESS_KEY_ID` | `None` | AWS credentials (falls back to deterministic heuristics if unset) |
| `AWS_SECRET_ACCESS_KEY` | `None` | AWS credentials (falls back to deterministic heuristics if unset) |
| `FORMPILOT_DEV_ALLOW_LOCAL` | `true` | Allows loopback file:// and localhost URLs during development |
| `FORMPILOT_STRICT_ORIGIN` | `true` | Enforces origin blocking on unauthorized domains |

---

## 6. Remote Handshake Verification Command

Reviewers can verify remote reachability using standard curl:
```bash
curl -X POST https://<remote-domain>/mcp \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}}'
```
Expected output:
```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "result": {
    "protocolVersion": "2025-11-25",
    "capabilities": {
      "tools": {
        "listChanged": false
      }
    },
    "serverInfo": {
      "name": "FormPilot-MCP-Server",
      "version": "1.0.0"
    },
    "negotiatedVersion": "2025-11-25"
  }
}
```

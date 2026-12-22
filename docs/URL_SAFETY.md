# FormPilot URL Safety Policy

## Overview

Allowing users to specify arbitrary web URLs creates security risks, including Server-Side Request Forgery (SSRF), local file disclosure, and unintended protocol execution. FormPilot enforces strict deterministic URL validation before any browser interaction occurs.

---

## Enforced Security Controls

### 1. Scheme Whitelist
- **Permitted**: `http`, `https`
- **Prohibited**: `file`, `ftp`, `gopher`, `data`, `javascript`, `blob`, `vbscript`
- *Development Mode Exception*: `file:///` is allowed only when `allow_local_dev=True` and the path strictly targets authorized local test form directories (`dynamic_form_bench/environments/forms`). Sensitive system paths (`/etc/`, `/windows/`, `/system32/`, `/proc/`, `/sys/`, `shadow`, `passwd`) are unconditionally blocked.

### 2. SSRF Protection
The safety validator blocks requests to internal infrastructure and metadata services:
- **Cloud Metadata Endpoints**: `169.254.169.254`, `metadata.google.internal`, `instance-data`
- **Link-Local Networks**: `169.254.0.0/16`
- **Reserved Broadcast Ranges**: `0.0.0.0/8`, `240.0.0.0/4`

### 3. Local Development Isolation
In production mode, connections to loopback interfaces (`127.0.0.1`, `localhost`, `::1`) are restricted. In local development and demonstration mode, loopback targets are permitted to support the internal test environment.

### 4. Service Classification
Target pages are classified before automation:
- **SUPPORTED**: Standard HTML forms, inputs, selects, textareas, accessible labels.
- **PARTIALLY_SUPPORTED**: Complex JavaScript components, non-standard elements, iframes.
- **UNSUPPORTED**: CAPTCHA challenges, payment gateways, banking authentication walls, multi-factor logins, destructive account management pages.

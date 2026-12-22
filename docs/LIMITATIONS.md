# LIMITATIONS & BOUNDARY SPECIFICATION (PHASE 12B)

**Product:** FormPilot  
**Phase:** 12B (Frontend & Backend Implementation)  
**Status:** Certified Engineering Boundary Record  

This document provides a transparent, scientifically grounded accounting of FormPilot's operational limitations, architectural boundaries, and environmental constraints.

---

## 1. Causal Discovery Limitations (Order-1 Atomic Probing)

FormPilot MVP implements **Order-1 Atomic Probing with Baseline Restoration**. While this mechanism guarantees safe, non-destructive exploration, it has well-defined theoretical boundaries established in Phase 11.7 validation:

### 1.1 Multi-Hop Chained Dependencies ($A \to B \to C$)
* **Form Benchmark Analogue:** `D3_01: International Cargo Customs Clearance`
* **Mechanism Limitation:** When FormPilot tests control $A$ (e.g., selecting `"Hazardous Materials"`), intermediate field $B$ (`chemical_category`) appears. Per the safety restoration protocol, FormPilot resets $A$ back to baseline (`""`). In the live DOM, resetting $A$ causes the form's client-side JavaScript to re-hide $B$.
* **Consequence:** In subsequent steps, $B$ is no longer in the active DOM and cannot be probed. The downstream target $C$ (`hazmat_license`) remains undiscovered.
* **Future Work:** Multi-hop discovery requires persistent branch rollouts or tree search rather than single-step atomic restoration.

### 1.2 Dual-Condition Conjunctive Dependencies ($(A \land B) \to C$)
* **Form Benchmark Analogue:** `D9_01: Special Access Program Verification`
* **Mechanism Limitation:** Target field $C$ (`security_token`) only appears when both $A$ (`clearance_tier = "Top Secret"`) AND $B$ (`jurisdiction = "Federal Judiciary"`) are selected simultaneously.
* **Consequence:** FormPilot tests candidate inputs one factor at a time (OFAT). Testing $A$ alone while $B$ is empty produces zero DOM mutations (`NO_EFFECT`). Testing $B$ alone produces zero DOM mutations. FormPilot concludes that neither control has an effect.
* **Future Work:** Order-2 joint factorial probing pairs are required to detect conjunctive gating.

---

## 2. Web Runtime & Browser Boundaries

### 2.1 Bot Protection & Anti-Automation Countermeasures
* **Limitation:** Commercial production websites often employ Cloudflare Turnstile, reCAPTCHA v3, Akamai Bot Manager, or behavioral biometric tracking.
* **Mitigation:** FormPilot implements a prominent **"Take Control" (Ctrl+T)** feature. When a bot challenge or CAPTCHA appears, the user can take manual control, solve the challenge, and hand control back to the agent.

### 2.2 Cross-Origin Iframes
* **Limitation:** Payment processors (Stripe Elements, PayPal iframes) isolate card inputs in cross-origin sandboxed iframes that block direct parent DOM inspection.
* **Mitigation:** FormPilot flags sandboxed iframes as non-probeable security boundaries and halts before unverified payment controls.

### 2.3 Canvas / Non-DOM Renderers
* **Limitation:** Web applications built with Flutter Web, WebGL, or pure HTML5 Canvas render UI elements as pixel bitmaps rather than inspectable DOM tree nodes.
* **Consequence:** `StateExtractor` requires semantic DOM elements (`<input>`, `<select>`, `<button>`). Pure canvas interfaces cannot be discovered using DOM state deltas without multimodal vision grounding.

---

## 3. Scale & Concurrency

* **Headless Browser Footprint:** Each active FormPilot session runs an isolated Playwright Chromium instance consuming approximately 80–120MB of RAM.
* **Single-Tenant MVP:** The MVP is engineered for single-user desktop or local server execution. Enterprise multi-tenant deployment requires a containerized browser worker pool (e.g., Browserbase or Dockerized Playwright workers).

---

## 4. Epistemic Trust Boundary

* **Unverified Prior Fallacy:** If Amazon Bedrock or an LLM hypothesizes an incorrect causal relationship, FormPilot will test it. However, because FormPilot strictly requires a physical browser state delta to confirm a rule, an incorrect hypothesis **never enters the Behavioral Graph**.
* **Safety Invariant:** The worst-case outcome of an incorrect hypothesis is an uninformative probe (wasting 1 probe from the budget), never an invalid or hallucinated submission.

# FormPilot Live Autofill Limitations & Boundaries

## Scope Boundaries

FormPilot is designed for dynamic web forms governed by client-side workflows, conditional visibility, and input dependencies. It deliberately does not attempt unrestricted autonomous web browsing across arbitrary sites.

---

## Supported Interactions

- Standard HTML5 form controls (`<input>`, `<select>`, `<textarea>`, `<button>`)
- Text, email, number, date, tel, password inputs
- Dropdown select boxes with standard option lists
- Radio button sets and checkboxes
- Client-side dynamic fields revealed by prerequisite selections
- Deterministic client-side validation (`required`, regex patterns, min/max bounds)
- Form submission with affirmative status banners

---

## Unsupported Scenarios & Safe Halts

When an unsupported scenario is encountered, FormPilot halts execution safely, explains the limitation to the user, and triggers Human Takeover (`Take Control`):

1. **CAPTCHA Challenges**:
   FormPilot does not attempt to bypass CAPTCHA, reCAPTCHA, hCaptcha, or Cloudflare Turnstile verification.

2. **Authentication Walls & Login Screens**:
   FormPilot does not guess credentials, bypass SSO, or handle SMS/MFA prompts.

3. **Financial & Payment Checkouts**:
   Forms containing credit card fields (Stripe Elements, PayPal checkout, CVV inputs) are marked UNSUPPORTED to prevent unauthorized financial transactions.

4. **Order-2 Conjunctive Gating**:
   Fields requiring two simultaneous inputs to be changed at once (logical AND condition) exceed single-variable atomic probing ($k=1$). FormPilot recognizes this boundary and prompts the human user to take control rather than generating combinatorial probes.

5. **Destructive Operations**:
   Actions labeled with irreversible administrative semantics (e.g. "Delete Account", "Purge Records", "Reset Database") are rejected by the safety guard during discovery.
